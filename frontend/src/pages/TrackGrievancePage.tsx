import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Clock, Search } from "lucide-react";
import { api } from "../services/api";
import { useAuth } from "../context/AuthContext";
import type { Grievance } from "../types";
import { ExplainableAICard } from "../components/grievance/ExplainableAICard";
import { PriorityBadge, StatusBadge } from "../components/common/Badges";

export function TrackGrievancePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { user } = useAuth();
  const [trackingId, setTrackingId] = useState(searchParams.get("id") || "VY-2026-00001");
  const [grievance, setGrievance] = useState<Grievance | null>(null);
  const [myGrievances, setMyGrievances] = useState<Grievance[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchById = async (id: string) => {
    if (!id.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.trackGrievance(id.trim());
      setGrievance(data);
    } catch (err) {
      setGrievance(null);
      setError(err instanceof Error ? err.message : "Grievance not found.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const paramId = searchParams.get("id");
    if (paramId) {
      setTrackingId(paramId);
      fetchById(paramId);
    } else {
      fetchById("VY-2026-00001");
    }
  }, [searchParams]);

  useEffect(() => {
    if (user) {
      api.getMyGrievances().then(setMyGrievances).catch(() => {});
    }
  }, [user]);

  const onSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearchParams({ id: trackingId.trim() });
  };

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
      <div>
        <h1 className="text-3xl font-bold text-[#101B2D]">Track Complaint Progress</h1>
        <p className="text-sm text-[#5579A6] mt-1">
          Enter your VYORA grievance ID to inspect routing, SLA deadlines, and resolution history.
        </p>
      </div>

      <form onSubmit={onSearch} className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[240px]">
          <Search className="w-4 h-4 text-[#5579A6] absolute left-3.5 top-3" />
          <input
            type="text"
            value={trackingId}
            onChange={(e) => setTrackingId(e.target.value)}
            placeholder="e.g., VY-2026-00001"
            className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-white border border-[#E7EBF0] text-sm focus:outline-none focus:border-[#21A6A0]"
          />
        </div>
        <button
          type="submit"
          className="px-5 py-2.5 rounded-lg bg-[#101B2D] hover:bg-[#243449] text-white text-sm font-semibold"
        >
          {loading ? "Searching..." : "Track Grievance"}
        </button>
      </form>

      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-sm text-red-700">
          {error}
        </div>
      )}

      {grievance && (
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-[#E7EBF0] shadow-sm p-6 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-[#21A6A0]">{grievance.tracking_id}</div>
                <h2 className="text-xl font-bold text-[#101B2D] mt-0.5">{grievance.subject}</h2>
                <p className="text-xs text-[#5579A6] mt-1">
                  {grievance.locality}, {grievance.mandal}, {grievance.district}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <PriorityBadge priority={grievance.priority} />
                <StatusBadge status={grievance.status} />
              </div>
            </div>

            <div className="p-4 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
              <div className="text-xs font-semibold text-[#5579A6] mb-1">
                Original Citizen Submission (Preserved)
              </div>
              <p className="text-sm text-[#101B2D] leading-relaxed">{grievance.original_text}</p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-sm">
              <div className="p-3 rounded-lg border border-[#E7EBF0]">
                <div className="text-xs text-[#5579A6]">Department &amp; Officer</div>
                <div className="font-semibold text-[#101B2D] mt-0.5">
                  {grievance.assigned_department_name || "Pending"}
                </div>
                <div className="text-xs text-[#243449]">
                  {grievance.assigned_officer_name || "Awaiting assignment"}
                </div>
              </div>
              <div className="p-3 rounded-lg border border-[#E7EBF0]">
                <div className="text-xs text-[#5579A6]">SLA Deadline</div>
                <div className="font-semibold text-[#101B2D] mt-0.5 flex items-center gap-1.5">
                  <Clock className="w-4 h-4 text-[#21A6A0]" />
                  <span>
                    {grievance.sla_deadline
                      ? new Date(grievance.sla_deadline).toLocaleString()
                      : "N/A"}
                  </span>
                </div>
                <div
                  className={`text-xs mt-0.5 font-medium ${
                    grievance.is_overdue ? "text-red-600" : "text-[#5579A6]"
                  }`}
                >
                  {grievance.status === "RESOLVED"
                    ? "Completed"
                    : grievance.time_remaining_hours !== null
                    ? grievance.is_overdue
                      ? `Overdue by ${Math.abs(grievance.time_remaining_hours)} hrs`
                      : `${grievance.time_remaining_hours} hrs remaining`
                    : ""}
                </div>
              </div>
              <div className="p-3 rounded-lg border border-[#E7EBF0]">
                <div className="text-xs text-[#5579A6]">Registered Acknowledgement</div>
                <p className="text-xs text-[#243449] mt-0.5 leading-relaxed">
                  {grievance.acknowledgement_text}
                </p>
              </div>
            </div>

            <div className="pt-3 border-t border-[#E7EBF0]">
              <h3 className="text-sm font-semibold text-[#101B2D] mb-3">Lifecycle Timeline</h3>
              <div className="space-y-3">
                {grievance.history.map((item) => (
                  <div key={item.id} className="flex items-start gap-3 text-xs">
                    <div className="w-2.5 h-2.5 rounded-full bg-[#21A6A0] mt-1 shrink-0" />
                    <div className="flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-[#101B2D]">
                          {item.to_status.replace(/_/g, " ")}
                        </span>
                        <span className="text-[#5579A6]">
                          {new Date(item.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-[#243449] mt-0.5">{item.remarks}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <ExplainableAICard grievance={grievance} />
        </div>
      )}

      {myGrievances.length > 0 && (
        <div className="bg-white rounded-xl border border-[#E7EBF0] p-5 space-y-3">
          <h3 className="text-sm font-bold text-[#101B2D]">Your Submitted Grievances</h3>
          <div className="divide-y divide-[#E7EBF0]">
            {myGrievances.slice(0, 6).map((g) => (
              <button
                key={g.id}
                type="button"
                onClick={() => setSearchParams({ id: g.tracking_id })}
                className="w-full py-2.5 flex items-center justify-between text-left hover:bg-[#F7F8FA] px-2 rounded"
              >
                <div>
                  <span className="text-xs font-semibold text-[#21A6A0]">{g.tracking_id}</span>
                  <span className="text-sm text-[#101B2D] ml-2">{g.subject}</span>
                </div>
                <StatusBadge status={g.status} />
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

