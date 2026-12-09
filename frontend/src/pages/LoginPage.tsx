import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { KeyRound, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";

const DEMO_ACCOUNTS = [
  { label: "District Admin", email: "admin@vyora.gov.in", pw: "Admin@123" },
  { label: "Water Officer", email: "water.officer@vyora.gov.in", pw: "Officer@123" },
  { label: "Electricity Officer", email: "power.officer@vyora.gov.in", pw: "Officer@123" },
  { label: "Citizen", email: "citizen@vyora.in", pw: "Citizen@123" },
];

export function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const user =
        mode === "login"
          ? await login(email, password)
          : await register({ name, email, phone: phone || undefined, password });

      if (user.role === "ADMIN") navigate("/admin");
      else if (user.role === "OFFICER") navigate("/officer");
      else navigate("/track");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-md mx-auto px-4 py-14 space-y-6">
      <div className="bg-white rounded-xl border border-[#E7EBF0] shadow-sm p-6 space-y-5">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-lg bg-[#101B2D] flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-[#21A6A0]" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-[#101B2D]">
              {mode === "login" ? "Portal Sign In" : "Citizen Registration"}
            </h1>
            <p className="text-xs text-[#5579A6]">
              Role-based access for Citizens, Department Officers, and Administrators
            </p>
          </div>
        </div>

        <div className="flex rounded-lg bg-[#F7F8FA] p-1 border border-[#E7EBF0] text-xs font-semibold">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`flex-1 py-1.5 rounded-md ${
              mode === "login" ? "bg-white text-[#101B2D] shadow-sm" : "text-[#5579A6]"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode("register")}
            className={`flex-1 py-1.5 rounded-md ${
              mode === "register" ? "bg-white text-[#101B2D] shadow-sm" : "text-[#5579A6]"
            }`}
          >
            Citizen Sign Up
          </button>
        </div>

        {error && (
          <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <>
              <div>
                <label className="block text-xs font-semibold text-[#243449] mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#243449] mb-1">
                  Mobile Number (Optional)
                </label>
                <input
                  type="text"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm"
                />
              </div>
            </>
          )}

          <div>
            <label className="block text-xs font-semibold text-[#243449] mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#243449] mb-1">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-lg bg-[#21A6A0] hover:bg-[#1B8E89] text-white text-sm font-semibold"
          >
            {loading ? "Authenticating..." : mode === "login" ? "Sign In" : "Create Account"}
          </button>
        </form>

        {mode === "login" && (
          <div className="pt-4 border-t border-[#E7EBF0] space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[#5579A6]">
              <KeyRound className="w-3.5 h-3.5" />
              <span>Hackathon Demo Accounts (Click to Autofill)</span>
            </div>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(acc.pw);
                  }}
                  className="text-left px-2.5 py-2 rounded-lg bg-[#F7F8FA] hover:bg-[#E7EBF0] border border-[#E7EBF0] text-xs"
                >
                  <div className="font-semibold text-[#101B2D]">{acc.label}</div>
                  <div className="text-[11px] text-[#5579A6] truncate">{acc.email}</div>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

