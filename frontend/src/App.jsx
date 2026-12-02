import { useState } from "react";
import DateNav from "./components/DateNav.jsx";
import RoomList from "./components/RoomList.jsx";
import BookingList from "./components/BookingList.jsx";
import SlotFinder from "./components/SlotFinder.jsx";

const FIRST_SEEDED_DAY = "2026-12-07";

export default function App() {
  const [date, setDate] = useState(FIRST_SEEDED_DAY);
  const [bookingRevision, setBookingRevision] = useState(0);

  return (
    <main>
      <header>
        <h1>RoomBook</h1>
        <DateNav date={date} onChange={setDate} />
      </header>
      <SlotFinder
        date={date}
        onDateChange={setDate}
        onBookingCreated={() => setBookingRevision((revision) => revision + 1)}
      />
      <div className="layout">
        <RoomList />
        <BookingList date={date} refreshKey={bookingRevision} />
      </div>
    </main>
  );
}
