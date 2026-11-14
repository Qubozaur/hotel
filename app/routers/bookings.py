from typing import Annotated

from fastapi import APIRouter, Query, status
from pydantic import AwareDatetime

from app.deps import CurrentUser, DbSession
from app.models import Booking
from app.schemas import BookingCreate, BookingRead, Page
from app.services import bookings as service

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("", response_model=BookingRead, status_code=status.HTTP_201_CREATED)
def create_booking(data: BookingCreate, db: DbSession, user: CurrentUser) -> Booking:
    return service.create_booking(db, user, data)


@router.get("", response_model=Page[BookingRead])
def list_bookings(
    db: DbSession,
    user: CurrentUser,
    room_id: int | None = None,
    starts_after: AwareDatetime | None = None,
    starts_before: AwareDatetime | None = None,
    include_cancelled: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[BookingRead]:
    """Regular users see their own bookings, admins see everyone's."""
    items, total = service.list_bookings(
        db,
        user,
        room_id=room_id,
        starts_after=starts_after,
        starts_before=starts_before,
        include_cancelled=include_cancelled,
        limit=limit,
        offset=offset,
    )
    return Page[BookingRead](
        items=[BookingRead.model_validate(b) for b in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{booking_id}", response_model=BookingRead)
def get_booking(booking_id: int, db: DbSession, user: CurrentUser) -> Booking:
    return service.get_booking_for_user(db, user, booking_id)


@router.post("/{booking_id}/cancel", response_model=BookingRead)
def cancel_booking(booking_id: int, db: DbSession, user: CurrentUser) -> Booking:
    return service.cancel_booking(db, user, booking_id)
