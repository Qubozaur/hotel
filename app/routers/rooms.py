from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import AdminUser, CurrentUser, DbSession
from app.errors import ConflictError, NotFoundError
from app.models import Room
from app.schemas import RoomAvailability, RoomCreate, RoomRead, RoomUpdate, TimeSlot
from app.services.bookings import room_availability

router = APIRouter(prefix="/rooms", tags=["rooms"])


def _get_room(db: DbSession, room_id: int) -> Room:
    room = db.get(Room, room_id)
    if room is None:
        raise NotFoundError("Room not found")
    return room


def _commit_room(db: DbSession) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("Room with this name already exists") from None


@router.get("", response_model=list[RoomRead])
def list_rooms(
    db: DbSession,
    _user: CurrentUser,
    min_capacity: Annotated[int | None, Query(ge=1)] = None,
    include_inactive: bool = False,
) -> list[Room]:
    query = select(Room).order_by(Room.name)
    if min_capacity is not None:
        query = query.where(Room.capacity >= min_capacity)
    if not include_inactive:
        query = query.where(Room.is_active.is_(True))
    return list(db.scalars(query).all())


@router.post("", response_model=RoomRead, status_code=status.HTTP_201_CREATED)
def create_room(data: RoomCreate, db: DbSession, _admin: AdminUser) -> Room:
    room = Room(**data.model_dump())
    db.add(room)
    _commit_room(db)
    return room


@router.get("/{room_id}", response_model=RoomRead)
def get_room(room_id: int, db: DbSession, _user: CurrentUser) -> Room:
    return _get_room(db, room_id)


@router.patch("/{room_id}", response_model=RoomRead)
def update_room(room_id: int, data: RoomUpdate, db: DbSession, _admin: AdminUser) -> Room:
    room = _get_room(db, room_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(room, field, value)
    _commit_room(db)
    return room


@router.get("/{room_id}/availability", response_model=RoomAvailability)
def get_availability(
    room_id: int, day: date, db: DbSession, _user: CurrentUser
) -> RoomAvailability:
    room = _get_room(db, room_id)
    slots = room_availability(db, room, day)
    return RoomAvailability(
        room_id=room.id,
        day=day,
        free_slots=[TimeSlot(start_at=start, end_at=end) for start, end in slots],
    )
