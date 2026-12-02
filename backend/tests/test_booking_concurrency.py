from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import app
from app.seed import seed


def test_concurrent_overlapping_bookings_only_allow_one(tmp_path):
    engine = create_engine(
        URL.create("sqlite", database=str(tmp_path / "concurrent-bookings.db")),
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with test_session() as db:
        seed(db)

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            payloads = [
                {
                    "room_id": 3,
                    "creator_id": creator_id,
                    "attendee_ids": [creator_id],
                    "title": f"Concurrent booking {creator_id}",
                    "start": "2026-12-08T10:00:00",
                    "end": "2026-12-08T10:30:00",
                }
                for creator_id in (1, 2)
            ]
            with ThreadPoolExecutor(max_workers=2) as executor:
                responses = list(
                    executor.map(
                        lambda payload: client.post("/bookings", json=payload),
                        payloads,
                    )
                )

        assert sorted(response.status_code for response in responses) == [201, 409]
        conflict = next(response for response in responses if response.status_code == 409)
        assert conflict.json()["detail"] == "Room is already booked for that time"
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override
        engine.dispose()
