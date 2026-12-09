import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Menu, ShieldCheck, X, LogOut, UserCircle2 } from "lucide-react";
import { useAuth } from "../../context/AuthContext";

export function Navbar() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navLinks = [
    { to: "/", label: "Overview" },
    { to: "/submit", label: "Submit Grievance" },
    { to: "/track", label: "Track Complaint" },
    { to: "/hub", label: "Intelligence Hub" },
    ...(user?.role === "OFFICER" || user?.role === "ADMIN"
      ? [
          { to: "/officer", label: "Officer Desk" },
          { to: "/geotrack", label: "GeoTrack Map" },
        ]
      : []),
    ...(user?.role === "ADMIN" ? [{ to: "/admin", label: "Admin Intelligence" }] : []),
  ];

  const handleLogout = () => {
    logout();
    navigate("/");
  };

  return (
    <header className="sticky top-0 z-40 bg-[#101B2D] text-white border-b border-[#243449]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-lg bg-[#21A6A0] flex items-center justify-center text-[#101B2D] font-bold">
            <ShieldCheck className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="text-base font-bold tracking-tight leading-none">VYORA AI</div>
            <div className="text-[11px] text-[#A9BCD3] tracking-wide">
              Civic Grievance Intelligence
            </div>
          </div>
        </Link>

        <nav className="hidden md:flex items-center gap-1">
          {navLinks.map((link) => {
            const active = location.pathname === link.to;
            return (
              <Link
                key={link.to}
                to={link.to}
                className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? "bg-[#243449] text-white"
                    : "text-[#CBD5E1] hover:text-white hover:bg-[#243449]/60"
                }`}
              >
                {link.label}
              </Link>
            );
          })}
        </nav>

        <div className="hidden md:flex items-center gap-3">
          {user ? (
            <div className="flex items-center gap-3">
              <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#243449] text-xs">
                <UserCircle2 className="w-4 h-4 text-[#21A6A0]" />
                <span className="font-medium">{user.name}</span>
                <span className="px-1.5 py-0.5 rounded bg-[#101B2D] text-[#21A6A0] font-semibold">
                  {user.role}
                </span>
              </div>
              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-[#CBD5E1] hover:text-white hover:bg-[#243449] transition-colors"
              >
                <LogOut className="w-4 h-4" />
                Sign out
              </button>
            </div>
          ) : (
            <Link
              to="/login"
              className="px-4 py-2 rounded-lg bg-[#21A6A0] hover:bg-[#1B8E89] text-white text-sm font-semibold transition-colors"
            >
              Portal Sign In
            </Link>
          )}
        </div>

        <button
          onClick={() => setMobileOpen(!mobileOpen)}
          className="md:hidden p-2 rounded-lg hover:bg-[#243449]"
          aria-label="Toggle menu"
        >
          {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="md:hidden bg-[#101B2D] border-t border-[#243449] px-4 py-3 space-y-1">
          {navLinks.map((link) => (
            <Link
              key={link.to}
              to={link.to}
              onClick={() => setMobileOpen(false)}
              className="block px-3 py-2 rounded-lg text-sm font-medium text-[#CBD5E1] hover:bg-[#243449] hover:text-white"
            >
              {link.label}
            </Link>
          ))}
          {user ? (
            <button
              onClick={() => {
                setMobileOpen(false);
                handleLogout();
              }}
              className="w-full text-left px-3 py-2 rounded-lg text-sm font-medium text-red-300 hover:bg-[#243449]"
            >
              Sign out ({user.role})
            </button>
          ) : (
            <Link
              to="/login"
              onClick={() => setMobileOpen(false)}
              className="block px-3 py-2 rounded-lg text-sm font-semibold text-[#21A6A0]"
            >
              Portal Sign In
            </Link>
          )}
        </div>
      )}
    </header>
  );
}

