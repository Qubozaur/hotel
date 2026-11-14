from datetime import date, datetime

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.models import BookingStatus, UserRole


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Users / auth ---


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        # bcrypt only uses the first 72 bytes; multi-byte characters count more than once.
        if len(value.encode()) > 72:
            raise ValueError("Password is too long")
        return value


class UserRead(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    role: UserRole
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- Rooms ---


class RoomCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    capacity: int = Field(gt=0, le=500)
    floor: int = Field(default=0, ge=-5, le=100)
    description: str | None = Field(default=None, max_length=500)


class RoomUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    capacity: int | None = Field(default=None, gt=0, le=500)
    floor: int | None = Field(default=None, ge=-5, le=100)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class RoomRead(ORMModel):
    id: int
    name: str
    capacity: int
    floor: int
    description: str | None
    is_active: bool


class TimeSlot(BaseModel):
    start_at: datetime
    end_at: datetime


class RoomAvailability(BaseModel):
    room_id: int
    day: date
    free_slots: list[TimeSlot]


# --- Bookings ---


class BookingCreate(BaseModel):
    room_id: int
    title: str = Field(min_length=1, max_length=200)
    start_at: AwareDatetime
    end_at: AwareDatetime

    @model_validator(mode="after")
    def end_after_start(self) -> "BookingCreate":
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be later than start_at")
        return self


class BookingRead(ORMModel):
    id: int
    room_id: int
    user_id: int
    title: str
    start_at: datetime
    end_at: datetime
    status: BookingStatus
    created_at: datetime


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
