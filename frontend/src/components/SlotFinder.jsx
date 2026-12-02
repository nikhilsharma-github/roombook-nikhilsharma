import { useEffect, useRef, useState } from "react";
import { createBooking, getRooms, getUsers, suggestSlots } from "../api.js";
import { formatTime } from "../dates.js";

const DURATIONS = [15, 30, 45, 60, 90, 120];

export default function SlotFinder({ date, onDateChange, onBookingCreated }) {
  const [rooms, setRooms] = useState([]);
  const [users, setUsers] = useState([]);
  const [optionsLoading, setOptionsLoading] = useState(true);
  const [optionsError, setOptionsError] = useState(null);
  const suggestionRequest = useRef(0);
  const [roomId, setRoomId] = useState("");
  const [requesterId, setRequesterId] = useState("");
  const [attendeeIds, setAttendeeIds] = useState([]);
  const [durationMinutes, setDurationMinutes] = useState(45);
  const [slots, setSlots] = useState([]);
  const [hasSearched, setHasSearched] = useState(false);
  const [suggestionLoading, setSuggestionLoading] = useState(false);
  const [suggestionError, setSuggestionError] = useState(null);
  const [bookingLoading, setBookingLoading] = useState(false);
  const [bookingError, setBookingError] = useState(null);
  const [notice, setNotice] = useState(null);

  useEffect(() => {
    let active = true;
    Promise.all([getRooms(), getUsers()])
      .then(([loadedRooms, loadedUsers]) => {
        if (!active) return;
        setRooms(loadedRooms);
        setUsers(loadedUsers);
        setRoomId(loadedRooms[0] ? String(loadedRooms[0].id) : "");
        setRequesterId(loadedUsers[0] ? String(loadedUsers[0].id) : "");
      })
      .catch((error) => {
        if (active) setOptionsError(error.message);
      })
      .finally(() => {
        if (active) setOptionsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    suggestionRequest.current += 1;
    setSlots([]);
    setHasSearched(false);
    setSuggestionLoading(false);
    setSuggestionError(null);
    setBookingError(null);
    setNotice(null);
  }, [date]);

  function clearSuggestions() {
    suggestionRequest.current += 1;
    setSlots([]);
    setHasSearched(false);
    setSuggestionLoading(false);
    setSuggestionError(null);
    setBookingError(null);
    setNotice(null);
  }

  async function loadSuggestions() {
    const requestId = ++suggestionRequest.current;
    setSuggestionLoading(true);
    setSuggestionError(null);
    try {
      const result = await suggestSlots(Number(roomId), {
        requester_id: Number(requesterId),
        attendee_ids: attendeeIds,
        duration_minutes: durationMinutes,
        date,
      });
      if (requestId !== suggestionRequest.current) return null;
      setSlots(result.slots);
      return result.slots;
    } catch (error) {
      if (requestId === suggestionRequest.current) {
        setSuggestionError(error.message);
      }
      return null;
    } finally {
      if (requestId === suggestionRequest.current) {
        setHasSearched(true);
        setSuggestionLoading(false);
      }
    }
  }

  async function handleFindSlots(event) {
    event.preventDefault();
    setSlots([]);
    setBookingError(null);
    setNotice(null);
    await loadSuggestions();
  }

  async function handleBook(slot) {
    setBookingLoading(true);
    setBookingError(null);
    setSuggestionError(null);
    setNotice(null);
    try {
      await createBooking({
        room_id: Number(roomId),
        creator_id: Number(requesterId),
        attendee_ids: attendeeIds,
        start: slot.start,
        end: slot.end,
      });
      setSlots([]);
      setNotice("Booking confirmed.");
      onBookingCreated();
    } catch (error) {
      if (error.status === 409) {
        setSlots([]);
        setNotice("That slot was just taken by someone else. Checking for updated slots...");
        const refreshedSlots = await loadSuggestions();
        if (refreshedSlots && refreshedSlots.length > 0) {
          setNotice("That slot was just taken by someone else. These are the latest available slots.");
        } else if (refreshedSlots) {
          setNotice("That slot was just taken by someone else, and no other slots are available.");
        } else {
          setNotice("That slot was taken, but updated slots could not be loaded. Please search again.");
        }
      } else {
        setBookingError(error.message);
      }
    } finally {
      setBookingLoading(false);
    }
  }

  function updateForm(update) {
    clearSuggestions();
    update();
  }

  const canSearch =
    !optionsLoading && !optionsError && rooms.length > 0 && users.length > 0;

  return (
    <section className="card slot-finder">
      <h2>Find a slot</h2>
      {optionsLoading && <p className="muted">Loading rooms and attendees...</p>}
      {optionsError && <p className="error" role="alert">{optionsError}</p>}
      {!optionsLoading && !optionsError && (rooms.length === 0 || users.length === 0) && (
        <p className="muted">Rooms and users are required before you can find a slot.</p>
      )}

      <form className="slot-form" onSubmit={handleFindSlots}>
        <label>
          Room
          <select
            value={roomId}
            onChange={(event) => updateForm(() => setRoomId(event.target.value))}
            disabled={!canSearch}
            required
          >
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.name} (seats {room.capacity})
              </option>
            ))}
          </select>
        </label>

        <label>
          Organizer
          <select
            value={requesterId}
            onChange={(event) => updateForm(() => setRequesterId(event.target.value))}
            disabled={!canSearch}
            required
          >
            {users.map((user) => (
              <option key={user.id} value={user.id}>
                {user.name} ({user.role})
              </option>
            ))}
          </select>
        </label>

        <label>
          Duration
          <select
            value={durationMinutes}
            onChange={(event) =>
              updateForm(() => setDurationMinutes(Number(event.target.value)))
            }
          >
            {DURATIONS.map((minutes) => (
              <option key={minutes} value={minutes}>
                {minutes} minutes
              </option>
            ))}
          </select>
        </label>

        <label>
          Date
          <input
            type="date"
            value={date}
            onChange={(event) => updateForm(() => onDateChange(event.target.value))}
            required
          />
        </label>

        <fieldset className="attendee-picker">
          <legend>Attendees</legend>
          {users.map((user) => (
            <label className="attendee-option" key={user.id}>
              <input
                type="checkbox"
                checked={attendeeIds.includes(user.id)}
                onChange={(event) => {
                  const checked = event.target.checked;
                  updateForm(() =>
                    setAttendeeIds((selected) =>
                      checked
                        ? [...selected, user.id]
                        : selected.filter((id) => id !== user.id),
                    ),
                  );
                }}
                disabled={!canSearch}
              />
              {user.name}
            </label>
          ))}
        </fieldset>

        <button type="submit" disabled={!canSearch || suggestionLoading}>
          {suggestionLoading ? "Finding slots..." : "Find available slots"}
        </button>
      </form>

      {suggestionError && <p className="error" role="alert">{suggestionError}</p>}
      {bookingError && <p className="error" role="alert">{bookingError}</p>}
      {notice && (
        <p className={notice.startsWith("That slot") ? "warning" : "notice"} role="status">
          {notice}
        </p>
      )}

      {slots.length > 0 && (
        <div className="suggested-slots">
          <h3>Suggested slots</h3>
          <ul>
            {slots.map((slot) => (
              <li key={slot.start}>
                <span className="time">
                  {formatTime(slot.start)}–{formatTime(slot.end)}
                </span>
                <button
                  type="button"
                  onClick={() => handleBook(slot)}
                  disabled={bookingLoading}
                >
                  {bookingLoading ? "Booking..." : "Book this slot"}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {!suggestionLoading && !suggestionError && slots.length === 0 && notice === null && (
        <p className="muted">
          {hasSearched
            ? "No slots are available for these preferences."
            : "Choose your preferences and find available slots."}
        </p>
      )}
    </section>
  );
}
