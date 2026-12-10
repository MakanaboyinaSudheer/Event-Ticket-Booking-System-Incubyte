/**
 * Application shell. Routes and pages are added in phase P6 (document 2, section 2.10).
 */
export default function App() {
  return (
    <main className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <header className="mx-auto max-w-5xl px-4 py-10">
        <h1 className="text-3xl font-bold tracking-tight">Event Ticket Booking</h1>
        <p className="mt-2 text-slate-600 dark:text-slate-400">
          Discover upcoming events and book your seats.
        </p>
      </header>
    </main>
  );
}
