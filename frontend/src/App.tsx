import React from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { Navbar } from "./components/layout/Navbar";
import { Footer } from "./components/layout/Footer";
import { IntelligenceHub } from "./components/chat/IntelligenceHub";
import { LandingPage } from "./pages/LandingPage";
import { SubmitGrievancePage } from "./pages/SubmitGrievancePage";
import { TrackGrievancePage } from "./pages/TrackGrievancePage";
import { LoginPage } from "./pages/LoginPage";
import { OfficerDashboardPage } from "./pages/OfficerDashboardPage";
import { AdminDashboardPage } from "./pages/AdminDashboardPage";
import { HubPage } from "./pages/HubPage";
import { GeoTrackMapPage } from "./pages/GeoTrackMapPage";

function ProtectedRoute({
  roles,
  children,
}: {
  roles: string[];
  children: React.ReactNode;
}) {
  const { user, loading } = useAuth();
  if (loading) return <div className="p-12 text-center text-sm text-[#5579A6]">Loading...</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

function AppShell() {
  const location = useLocation();
  const showFloatingHub = location.pathname !== "/hub";

  return (
    <div className="min-h-screen flex flex-col bg-[#F7F8FA]">
      <Navbar />
      <main className="flex-1">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/submit" element={<SubmitGrievancePage />} />
          <Route path="/track" element={<TrackGrievancePage />} />
          <Route path="/hub" element={<HubPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/officer"
            element={
              <ProtectedRoute roles={["OFFICER", "ADMIN"]}>
                <OfficerDashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/geotrack"
            element={
              <ProtectedRoute roles={["OFFICER", "ADMIN"]}>
                <GeoTrackMapPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin"
            element={
              <ProtectedRoute roles={["ADMIN"]}>
                <AdminDashboardPage />
              </ProtectedRoute>
            }
          />
        </Routes>
      </main>
      <Footer />
      {showFloatingHub && <IntelligenceHub />}
    </div>
  );
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppShell />
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
