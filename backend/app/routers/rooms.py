from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import Booking, Room, User
from ..scheduling import overlaps
from ..schemas import (
    RoomIn,
    RoomOut,
    SlotOut,
    SuggestSlotsIn,
    SuggestSlotsOut,
)

router = APIRouter(prefix="/rooms", tags=["rooms"])


@router.get("", response_model=list[RoomOut])
def list_rooms(db: Session = Depends(get_db)):
    return db.scalars(select(Room).order_by(Room.id)).all()


@router.get("/{room_id}", response_model=RoomOut)
def get_room(room_id: int, db: Session = Depends(get_db)):
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")
    return room


@router.post("", response_model=RoomOut, status_code=201)
def create_room(payload: RoomIn, db: Session = Depends(get_db)):
    room = Room(name=payload.name, capacity=payload.capacity)
    db.add(room)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A room with that name already exists")
    return room


@router.post("/{room_id}/suggest", response_model=SuggestSlotsOut)
def suggest_slots(
    room_id: int,
    payload: SuggestSlotsIn,
    db: Session = Depends(get_db),
):
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")

    requester = db.get(User, payload.requester_id)
    if requester is None:
        raise HTTPException(status_code=404, detail="Requester not found")

    participant_ids = set(payload.attendee_ids)
    participant_ids.add(payload.requester_id)
    participants = db.scalars(select(User).where(User.id.in_(participant_ids))).all()
    if len(participants) != len(participant_ids):
        raise HTTPException(status_code=400, detail="Unknown attendee")

    if room.name == "Board Room" and any(
        participant.role == "intern" for participant in participants
    ):
        print("Intern cant book a Board room, its a restriction")
        return SuggestSlotsOut(slots=[])

    if payload.date.weekday() >= 5:
        print("Cant perfom bookings on Weekends like saturday or sunday")
        return SuggestSlotsOut(slots=[])

    ist = ZoneInfo("Asia/Kolkata")
    day_start = datetime.combine(payload.date, time(hour=9, minute=30))
    working_end = datetime.combine(payload.date, time(hour=18, minute=30))
    lunch_start = datetime.combine(payload.date, time(hour=13))
    lunch_end = datetime.combine(payload.date, time(hour=14))
    duration = timedelta(minutes=payload.duration_minutes)

    room_bookings = db.scalars(
        select(Booking)
        .where(Booking.room_id == room.id)
        .options(selectinload(Booking.attendees))
    ).all()
    participant_bookings = db.scalars(
        select(Booking)
        .join(Booking.attendees)
        .where(User.id.in_(participant_ids))
        .where(Booking.start >= datetime.combine(payload.date, time.min))
        .where(Booking.start < datetime.combine(payload.date, time.min) + timedelta(days=1))
        .options(selectinload(Booking.attendees))
        .distinct()
    ).all()

    slots: list[SlotOut] = []
    candidate = day_start
    while candidate + duration <= working_end and len(slots) < 3:
        candidate_end = candidate + duration

        if payload.duration_minutes > 30:
            if overlaps(candidate, candidate_end, lunch_start, lunch_end):
                candidate += timedelta(minutes=15)
                continue

        room_available = True
        for booking in room_bookings:
            buffered_end = booking.end
            if booking.end - booking.start > timedelta(hours=1):
                buffered_end += timedelta(minutes=15)
            if overlaps(candidate, candidate_end, booking.start, buffered_end):
                room_available = False
                break

        if duration > timedelta(hours=1):
            cleaning_end = candidate_end + timedelta(minutes=15)
            for booking in room_bookings:
                if overlaps(candidate_end, cleaning_end, booking.start, booking.end):
                    room_available = False
                    break

        attendee_available = all(
            not overlaps(candidate, candidate_end, booking.start, booking.end)
            for booking in participant_bookings
        )

        if room_available and attendee_available:
            slots.append(
                SlotOut(
                    start=candidate.replace(tzinfo=ist),
                    end=candidate_end.replace(tzinfo=ist),
                )
            )

        candidate += timedelta(minutes=15)

    return SuggestSlotsOut(slots=slots)
