from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import ConflictError, ForbiddenError, NotFoundError, RuleViolationError
from app.models import Booking, BookingStatus, Room, User, UserRole
from app.schemas import BookingCreate

Interval = tuple[datetime, datetime]

OVERLAP_MESSAGE = "Room is already booked in this time slot"


def free_slots(window: Interval, busy: Iterable[Interval]) -> list[Interval]:
    """Return the gaps inside `window` not covered by any `busy` interval.

    `busy` must be sorted by start time; intervals may overlap or stick out of the window.
    """
    window_start, window_end = window
    slots: list[Interval] = []
    cursor = window_start
    for start, end in busy:
        if start > cursor:
            slots.append((cursor, min(start, window_end)))
        cursor = max(cursor, end)
        if cursor >= window_end:
            break
    if cursor < window_end:
        slots.append((cursor, window_end))
    return [(s, e) for s, e in slots if s < e]


def _overlapping(room_id: int, start: datetime, end: datetime):
    # Half-open intervals [start, end): back-to-back bookings do not overlap.
    return select(Booking).where(
        Booking.room_id == room_id,
        Booking.status == BookingStatus.ACTIVE,
        Booking.start_at < end,
        Booking.end_at > start,
    )


def create_booking(
    db: Session, user: User, data: BookingCreate, now: datetime | None = None
) -> Booking:
    settings = get_settings()
    now = now or datetime.now(UTC)
    start = data.start_at.astimezone(UTC)
    end = data.end_at.astimezone(UTC)

    # Lock the room row so concurrent bookings of the same room are serialised
    # (SELECT ... FOR UPDATE on PostgreSQL, no-op on SQLite).
    room = db.get(Room, data.room_id, with_for_update=True)
    if room is None or not room.is_active:
        raise NotFoundError("Room not found")

    if start <= now:
        raise RuleViolationError("Booking must start in the future")
    duration = end - start
    if duration < timedelta(minutes=settings.min_booking_minutes):
        raise RuleViolationError(
            f"Booking must last at least {settings.min_booking_minutes} minutes"
        )
    if duration > timedelta(minutes=settings.max_booking_minutes):
        raise RuleViolationError(
            f"Booking cannot last longer than {settings.max_booking_minutes} minutes"
        )

    if db.scalar(_overlapping(room.id, start, end).limit(1)) is not None:
        raise ConflictError(OVERLAP_MESSAGE)

    booking = Booking(
        room_id=room.id, user_id=user.id, title=data.title, start_at=start, end_at=end
    )
    db.add(booking)
    try:
        db.commit()
    except IntegrityError:
        # The exclusion constraint caught a race the check above could not see.
        db.rollback()
        raise ConflictError(OVERLAP_MESSAGE) from None
    return booking


def get_booking_for_user(db: Session, user: User, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("Booking not found")
    if booking.user_id != user.id and user.role != UserRole.ADMIN:
        raise ForbiddenError("You can only access your own bookings")
    return booking


def cancel_booking(
    db: Session, user: User, booking_id: int, now: datetime | None = None
) -> Booking:
    now = now or datetime.now(UTC)
    booking = get_booking_for_user(db, user, booking_id)
    if booking.status == BookingStatus.CANCELLED:
        raise ConflictError("Booking is already cancelled")
    if booking.start_at <= now:
        raise ConflictError("Cannot cancel a booking that has already started")

    booking.status = BookingStatus.CANCELLED
    db.commit()
    return booking


def list_bookings(
    db: Session,
    user: User,
    *,
    room_id: int | None = None,
    starts_after: datetime | None = None,
    starts_before: datetime | None = None,
    include_cancelled: bool = False,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Booking], int]:
    query = select(Booking)
    if user.role != UserRole.ADMIN:
        query = query.where(Booking.user_id == user.id)
    if room_id is not None:
        query = query.where(Booking.room_id == room_id)
    if starts_after is not None:
        query = query.where(Booking.start_at >= starts_after)
    if starts_before is not None:
        query = query.where(Booking.start_at < starts_before)
    if not include_cancelled:
        query = query.where(Booking.status == BookingStatus.ACTIVE)

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(
        query.order_by(Booking.start_at, Booking.id).limit(limit).offset(offset)
    ).all()
    return list(items), total


def room_availability(db: Session, room: Room, day: date) -> list[Interval]:
    settings = get_settings()
    midnight = datetime(day.year, day.month, day.day, tzinfo=UTC)
    window = (
        midnight + timedelta(hours=settings.opening_hour),
        midnight + timedelta(hours=settings.closing_hour),
    )
    bookings = db.scalars(_overlapping(room.id, *window).order_by(Booking.start_at)).all()
    return free_slots(window, ((b.start_at, b.end_at) for b in bookings))
