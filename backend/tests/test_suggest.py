def suggest(client, room_id=3, requester_id=3, attendee_ids=None, duration=45, day="2026-12-07"):
    return client.post(
        f"/rooms/{room_id}/suggest",
        json={
            "requester_id": requester_id,
            "attendee_ids": attendee_ids or [],
            "duration_minutes": duration,
            "date": day,
        },
    )


def test_suggest_returns_three_earliest_valid_slots(client):
    res = suggest(client, room_id=3, requester_id=3, attendee_ids=[1, 2], duration=45)
    assert res.status_code == 200
    slots = res.json()["slots"]
    assert len(slots) == 3
    assert slots[0]["start"].endswith("+05:30")
    assert slots[0]["start"] == "2026-12-07T12:15:00+05:30"
    assert slots[0]["end"] == "2026-12-07T13:00:00+05:30"
    assert slots == sorted(slots, key=lambda slot: slot["start"])


def test_suggest_checks_attendee_in_any_room(client):
    res = suggest(client, room_id=3, requester_id=1, attendee_ids=[], duration=30)
    assert res.status_code == 200
    slots = res.json()["slots"]
    assert all(slot["start"] not in {
        "2026-12-07T09:30:00+05:30",
        "2026-12-07T15:00:00+05:30",
        "2026-12-07T15:30:00+05:30",
        "2026-12-07T16:00:00+05:30",
    } for slot in slots)


def test_suggest_rejects_intern_on_board_room(client):
    res = suggest(client, room_id=2, requester_id=4, duration=30)
    assert res.status_code == 200
    assert res.json() == {"slots": []}


def test_suggest_lunch_rule_allows_meetings_up_to_30_minutes(client):
    short = suggest(client, room_id=3, requester_id=6, duration=30)
    assert short.status_code == 200
    assert any(
        slot["start"] == "2026-12-07T13:00:00+05:30"
        and slot["end"] == "2026-12-07T13:30:00+05:30"
        for slot in short.json()["slots"]
    )

    long = suggest(client, room_id=3, requester_id=6, duration=45)
    assert long.status_code == 200
    assert all(
        not (
            slot["start"] < "2026-12-07T14:00:00+05:30"
            and slot["end"] > "2026-12-07T13:00:00+05:30"
        )
        for slot in long.json()["slots"]
    )


def test_suggest_uses_cleaning_buffer_after_long_room_booking(client):
    res = suggest(client, room_id=1, requester_id=6, duration=75)
    assert res.status_code == 200
    assert "2026-12-07T09:30:00+05:30" not in {
        slot["start"] for slot in res.json()["slots"]
    }
    assert all(slot["end"] <= "2026-12-07T18:30:00+05:30" for slot in res.json()["slots"])


def test_suggest_rejects_invalid_duration(client):
    res = suggest(client, room_id=3, duration=40)
    assert res.status_code == 422


def test_suggest_returns_no_slots_on_weekend(client):
    res = suggest(client, room_id=3, day="2026-12-12")
    assert res.status_code == 200
    assert res.json() == {"slots": []}
