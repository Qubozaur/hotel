from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Booking, BookingStatus
from tests.conftest import IS_POSTGRES, iso, tomorrow_at


def book(client, headers, room_id, start, end, title="Sprint planning"):
    return client.post(
        "/bookings",
        json={"room_id": room_id, "title": title, "start_at": iso(start), "end_at": iso(end)},
        headers=headers,
    )


def test_create_booking(client, user_headers, room):
    response = book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11))

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "active"
    assert datetime.fromisoformat(body["start_at"]) == tomorrow_at(10)


def test_booking_times_are_normalised_to_utc(client, user_headers, room):
    warsaw = datetime.fromisoformat(tomorrow_at(10).strftime("%Y-%m-%dT12:00:00+02:00"))

    response = book(client, user_headers, room.id, warsaw, warsaw + timedelta(hours=1))

    assert response.status_code == 201
    assert datetime.fromisoformat(response.json()["start_at"]) == tomorrow_at(10)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (tomorrow_at(10), tomorrow_at(12)),  # same slot
        (tomorrow_at(9, 30), tomorrow_at(10, 30)),  # overlaps the beginning
        (tomorrow_at(10, 15), tomorrow_at(10, 45)),  # inside
        (tomorrow_at(9), tomorrow_at(13)),  # covers it entirely
    ],
)
def test_overlapping_booking_is_rejected(client, user_headers, other_headers, room, start, end):
    assert book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(12)).status_code == 201

    response = book(client, other_headers, room.id, start, end)

    assert response.status_code == 409


def test_back_to_back_bookings_are_allowed(client, user_headers, room):
    assert book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11)).status_code == 201
    assert book(client, user_headers, room.id, tomorrow_at(11), tomorrow_at(12)).status_code == 201


def test_same_slot_in_different_rooms_is_allowed(client, user_headers, admin_headers, room):
    other = client.post("/rooms", json={"name": "Second", "capacity": 4}, headers=admin_headers)

    assert book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11)).status_code == 201
    assert (
        book(client, user_headers, other.json()["id"], tomorrow_at(10), tomorrow_at(11)).status_code
        == 201
    )


def test_booking_in_the_past_is_rejected(client, user_headers, room):
    start = datetime.now(UTC) - timedelta(hours=2)

    response = book(client, user_headers, room.id, start, start + timedelta(hours=1))

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (tomorrow_at(10), tomorrow_at(10, 5)),  # shorter than 15 minutes
        (tomorrow_at(8), tomorrow_at(17)),  # longer than 8 hours
        (tomorrow_at(11), tomorrow_at(10)),  # ends before it starts
    ],
)
def test_invalid_duration_is_rejected(client, user_headers, room, start, end):
    assert book(client, user_headers, room.id, start, end).status_code == 422


def test_naive_datetime_is_rejected(client, user_headers, room):
    response = client.post(
        "/bookings",
        json={
            "room_id": room.id,
            "title": "No timezone",
            "start_at": "2030-01-01T10:00:00",
            "end_at": "2030-01-01T11:00:00",
        },
        headers=user_headers,
    )

    assert response.status_code == 422


def test_cannot_book_inactive_room(client, user_headers, admin_headers, room):
    client.patch(f"/rooms/{room.id}", json={"is_active": False}, headers=admin_headers)

    assert book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11)).status_code == 404


def test_cancel_frees_the_slot(client, user_headers, other_headers, room):
    booking_id = book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11)).json()["id"]

    cancel = client.post(f"/bookings/{booking_id}/cancel", headers=user_headers)
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"

    assert book(client, other_headers, room.id, tomorrow_at(10), tomorrow_at(11)).status_code == 201


def test_cannot_cancel_twice(client, user_headers, room):
    booking_id = book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11)).json()["id"]
    client.post(f"/bookings/{booking_id}/cancel", headers=user_headers)

    assert client.post(f"/bookings/{booking_id}/cancel", headers=user_headers).status_code == 409


def test_cannot_cancel_started_booking(client, db, user_headers, room):
    me = client.get("/auth/me", headers=user_headers).json()
    started = Booking(
        room_id=room.id,
        user_id=me["id"],
        title="Ongoing",
        start_at=datetime.now(UTC) - timedelta(minutes=30),
        end_at=datetime.now(UTC) + timedelta(minutes=30),
    )
    db.add(started)
    db.commit()

    assert client.post(f"/bookings/{started.id}/cancel", headers=user_headers).status_code == 409


def test_users_cannot_touch_each_others_bookings(client, user_headers, other_headers, room):
    booking_id = book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11)).json()["id"]

    assert client.get(f"/bookings/{booking_id}", headers=other_headers).status_code == 403
    assert client.post(f"/bookings/{booking_id}/cancel", headers=other_headers).status_code == 403


def test_admin_can_cancel_any_booking(client, user_headers, admin_headers, room):
    booking_id = book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11)).json()["id"]

    assert client.post(f"/bookings/{booking_id}/cancel", headers=admin_headers).status_code == 200


def test_list_shows_only_own_bookings_with_pagination(
    client, user_headers, other_headers, admin_headers, room
):
    for hour in (9, 10, 11):
        book(client, user_headers, room.id, tomorrow_at(hour), tomorrow_at(hour + 1))
    book(client, other_headers, room.id, tomorrow_at(14), tomorrow_at(15))

    page = client.get("/bookings?limit=2&offset=0", headers=user_headers).json()
    assert page["total"] == 3
    assert [datetime.fromisoformat(b["start_at"]).hour for b in page["items"]] == [9, 10]

    second = client.get("/bookings?limit=2&offset=2", headers=user_headers).json()
    assert len(second["items"]) == 1

    assert client.get("/bookings", headers=admin_headers).json()["total"] == 4


def test_list_hides_cancelled_unless_requested(client, user_headers, room):
    booking_id = book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11)).json()["id"]
    client.post(f"/bookings/{booking_id}/cancel", headers=user_headers)

    assert client.get("/bookings", headers=user_headers).json()["total"] == 0
    assert client.get("/bookings?include_cancelled=true", headers=user_headers).json()["total"] == 1


def test_availability_lists_free_slots(client, user_headers, room):
    book(client, user_headers, room.id, tomorrow_at(10), tomorrow_at(11))
    book(client, user_headers, room.id, tomorrow_at(13), tomorrow_at(14, 30))
    day = tomorrow_at(0).date().isoformat()

    response = client.get(f"/rooms/{room.id}/availability?day={day}", headers=user_headers)

    assert response.status_code == 200
    slots = [
        (datetime.fromisoformat(s["start_at"]), datetime.fromisoformat(s["end_at"]))
        for s in response.json()["free_slots"]
    ]
    assert slots == [
        (tomorrow_at(8), tomorrow_at(10)),
        (tomorrow_at(11), tomorrow_at(13)),
        (tomorrow_at(14, 30), tomorrow_at(20)),
    ]


@pytest.mark.skipif(not IS_POSTGRES, reason="exclusion constraint exists only on PostgreSQL")
def test_database_rejects_overlap_even_without_application_check(db, make_user, room):
    user = make_user("race@example.com")
    db.add_all(
        [
            Booking(
                room_id=room.id,
                user_id=user.id,
                title="A",
                start_at=tomorrow_at(10),
                end_at=tomorrow_at(12),
            ),
            Booking(
                room_id=room.id,
                user_id=user.id,
                title="B",
                start_at=tomorrow_at(11),
                end_at=tomorrow_at(13),
            ),
        ]
    )

    with pytest.raises(IntegrityError):
        db.commit()


@pytest.mark.skipif(not IS_POSTGRES, reason="exclusion constraint exists only on PostgreSQL")
def test_database_allows_overlap_with_cancelled_booking(db, make_user, room):
    user = make_user("race@example.com")
    db.add_all(
        [
            Booking(
                room_id=room.id,
                user_id=user.id,
                title="Cancelled",
                start_at=tomorrow_at(10),
                end_at=tomorrow_at(12),
                status=BookingStatus.CANCELLED,
            ),
            Booking(
                room_id=room.id,
                user_id=user.id,
                title="New",
                start_at=tomorrow_at(10),
                end_at=tomorrow_at(12),
            ),
        ]
    )

    db.commit()
