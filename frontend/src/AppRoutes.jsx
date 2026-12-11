import { Route, Routes } from "react-router-dom";
import { AdminRoute, ProtectedRoute } from "./auth/RouteGuards.jsx";
import Navbar from "./components/Navbar.jsx";
import AdminDashboardPage from "./pages/AdminDashboardPage.jsx";
import AdminEventFormPage from "./pages/AdminEventFormPage.jsx";
import EventDetailPage from "./pages/EventDetailPage.jsx";
import EventsPage from "./pages/EventsPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import MyBookingsPage from "./pages/MyBookingsPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";
import MyTicketsPage from "./pages/MyTicketsPage.jsx";
import ScannerPage from "./pages/ScannerPage.jsx";

export default function AppRoutes() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <Navbar />
      <main id="main-content" className="mx-auto max-w-6xl px-4 py-8">
        <Routes>
          <Route path="/" element={<EventsPage />} />
          <Route path="/events/:id" element={<EventDetailPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route
            path="/bookings"
            element={
              <ProtectedRoute>
                <MyBookingsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/tickets/:bookingId"
            element={
              <ProtectedRoute>
                <MyTicketsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin"
            element={
              <AdminRoute>
                <AdminDashboardPage />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/events/new"
            element={
              <AdminRoute>
                <AdminEventFormPage />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/events/:id"
            element={
              <AdminRoute>
                <AdminEventFormPage />
              </AdminRoute>
            }
          />
          <Route
            path="/admin/scanner"
            element={
              <AdminRoute>
                <ScannerPage />
              </AdminRoute>
            }
          />
        </Routes>
      </main>
    </div>
  );
}
