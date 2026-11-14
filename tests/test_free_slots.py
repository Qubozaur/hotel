from datetime import UTC, datetime

from app.services.bookings import free_slots


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2030, 1, 1, hour, minute, tzinfo=UTC)


WINDOW = (at(8), at(20))


def test_empty_day_is_one_big_slot():
    assert free_slots(WINDOW, []) == [WINDOW]


def test_gaps_between_bookings():
    busy = [(at(9), at(10)), (at(12), at(13))]

    assert free_slots(WINDOW, busy) == [(at(8), at(9)), (at(10), at(12)), (at(13), at(20))]


def test_bookings_sticking_out_of_the_window_are_clipped():
    busy = [(at(7), at(9)), (at(19), at(21))]

    assert free_slots(WINDOW, busy) == [(at(9), at(19))]


def test_back_to_back_bookings_leave_no_empty_slot():
    busy = [(at(8), at(10)), (at(10), at(12))]

    assert free_slots(WINDOW, busy) == [(at(12), at(20))]


def test_fully_booked_day_has_no_slots():
    assert free_slots(WINDOW, [(at(6), at(22))]) == []
