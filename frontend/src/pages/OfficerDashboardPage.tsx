import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, Clock, MapPin, Search, X } from "lucide-react";
import { api } from "../services/api";
import { useAuth } from "../context/AuthContext";
import type { Department, Grievance, SLAOverview } from "../types";
import { PriorityBadge, StatusBadge } from "../components/common/Badges";
import { ExplainableAICard } from "../components/grievance/ExplainableAICard";

export function OfficerDashboardPage() {
  const { user } = useAuth();
  const [grievances, setGrievances] = useState<Grievance[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [sla, setSla] = useState<SLAOverview | null>(null);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [priority, setPriority] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [overdueOnly, setOverdueOnly] = useState(false);

  const [selected, setSelected] = useState<Grievance | null>(null);
  const [nextStatus, setNextStatus] = useState("IN_PROGRESS");
  const [remarks, setRemarks] = useState("");
  const [reassignDeptId, setReassignDeptId] = useState<number | "">("");
  const [saving, setSaving] = useState(false);

  const loadData = async () => {
    const [listRes, slaRes, deptsRes] = await Promise.all([
      api.listGrievances({
        search,
        category: categoryFilter || undefined,
        priority,
        status: statusFilter,
        overdue_only: overdueOnly || undefined,
        page_size: 50,
      }),
      api.getSLAOverview(),
      api.getDepartments(),
    ]);
    setGrievances(listRes.items);
    setSla(slaRes);
    setDepartments(deptsRes);
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, [search, categoryFilter, priority, statusFilter, overdueOnly]);

  const categoryOptions = Array.from(
    new Set(departments.filter((d) => d.is_active).map((d) => d.name))
  );

  const handleStatusSave = async () => {
    if (!selected) return;
    setSaving(true);
    try {
      const updated = await api.updateGrievanceStatus(selected.id, {
        status: nextStatus,
        remarks: remarks || `Updated to ${nextStatus}`,
      });
      setSelected(updated);
      setRemarks("");
      await loadData();
    } finally {
      setSaving(false);
    }
  };

  const handleReassign = async () => {
    if (!selected || !reassignDeptId) return;
    setSaving(true);
    try {
      const updated = await api.reassignGrievance(selected.id, {
        department_id: Number(reassignDeptId),
        remarks: remarks || "Reassigned by officer.",
      });
      setSelected(updated);
      setRemarks("");
      await loadData();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#101B2D]">Officer Operations Workspace</h1>
          <p className="text-sm text-[#5579A6]">
            {user?.department_name
              ? `Assigned Department: ${user.department_name}`
              : "Cross-Department Queue"}{" "}
            • PII-protected operational view
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Link
            to="/geotrack"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#21A6A0] hover:bg-[#1B8E89] text-white text-xs font-semibold"
          >
            <MapPin className="w-3.5 h-3.5" />
            Open GeoTrack Map
          </Link>
          {sla && (
            <div className="flex flex-wrap gap-3 text-xs">
              <div className="px-3 py-2 rounded-lg bg-white border border-[#E7EBF0]">
                Active: <strong className="text-[#101B2D]">{sla.total_active}</strong>
              </div>
              <div className="px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-800">
                Approaching SLA: <strong>{sla.approaching_deadline}</strong>
              </div>
              <div className="px-3 py-2 rounded-lg bg-red-50 border border-red-200 text-red-700">
                Overdue: <strong>{sla.overdue}</strong>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 flex flex-wrap gap-3 items-center">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-[#5579A6] absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ID, subject, locality..."
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-[#E7EBF0] text-sm"
          />
        </div>
        <select
          aria-label="Filter by category"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm bg-white"
        >
          <option value="">All Categories</option>
          {categoryOptions.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>
        <select
          value={priority}
          onChange={(e) => setPriority(e.target.value)}
          className="px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm bg-white"
        >
          <option value="">All Priorities</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="HIGH">HIGH</option>
          <option value="MEDIUM">MEDIUM</option>
          <option value="LOW">LOW</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm bg-white"
        >
          <option value="">All Statuses</option>
          <option value="ASSIGNED">ASSIGNED</option>
          <option value="IN_PROGRESS">IN PROGRESS</option>
          <option value="PENDING_VERIFICATION">PENDING VERIFICATION</option>
          <option value="ESCALATED">ESCALATED</option>
          <option value="RESOLVED">RESOLVED</option>
        </select>
        <label className="inline-flex items-center gap-2 text-xs font-medium text-[#243449] px-2">
          <input
            type="checkbox"
            checked={overdueOnly}
            onChange={(e) => setOverdueOnly(e.target.checked)}
          />
          Overdue Only
        </label>
      </div>

      {/* Queue Table */}
      <div className="bg-white rounded-xl border border-[#E7EBF0] shadow-sm overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-[#F7F8FA] border-b border-[#E7EBF0] text-xs font-semibold text-[#5579A6]">
            <tr>
              <th className="px-4 py-3">Tracking ID</th>
              <th className="px-4 py-3">Grievance &amp; Location</th>
              <th className="px-4 py-3">Subcategory</th>
              <th className="px-4 py-3">Priority</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">SLA</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E7EBF0]">
            {grievances.map((g) => (
              <tr key={g.id} className="hover:bg-[#F7F8FA]/70">
                <td className="px-4 py-3 font-semibold text-[#21A6A0] whitespace-nowrap">
                  {g.tracking_id}
                </td>
                <td className="px-4 py-3">
                  <div className="font-medium text-[#101B2D]">{g.subject}</div>
                  <div className="text-xs text-[#5579A6]">
                    {g.locality}, {g.district}
                  </div>
                </td>
                <td className="px-4 py-3 text-xs text-[#243449]">{g.predicted_subcategory}</td>
                <td className="px-4 py-3">
                  <PriorityBadge priority={g.priority} />
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={g.status} />
                </td>
                <td className="px-4 py-3 text-xs whitespace-nowrap">
                  {g.status === "RESOLVED" ? (
                    <span className="text-emerald-700 font-medium">Resolved</span>
                  ) : g.is_overdue ? (
                    <span className="inline-flex items-center gap-1 text-red-600 font-semibold">
                      <AlertCircle className="w-3.5 h-3.5" />
                      Overdue
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[#243449]">
                      <Clock className="w-3.5 h-3.5 text-[#21A6A0]" />
                      {g.time_remaining_hours}h left
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    onClick={() => {
                      setSelected(g);
                      setNextStatus(g.status === "ASSIGNED" ? "IN_PROGRESS" : "RESOLVED");
                      setReassignDeptId(g.assigned_department_id || "");
                    }}
                    className="px-3 py-1.5 rounded-lg bg-[#101B2D] hover:bg-[#243449] text-white text-xs font-medium"
                  >
                    Manage
                  </button>
                </td>
              </tr>
            ))}
            {grievances.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-sm text-[#5579A6]">
                  No grievances match the selected filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Detail & Update Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-[#F7F8FA] rounded-xl max-w-3xl w-full max-h-[90vh] overflow-y-auto p-6 space-y-5 shadow-xl border border-[#E7EBF0]">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-[#21A6A0]">{selected.tracking_id}</div>
                <h2 className="text-xl font-bold text-[#101B2D]">{selected.subject}</h2>
              </div>
              <button
                onClick={() => setSelected(null)}
                className="p-1.5 rounded-lg hover:bg-[#E7EBF0]"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 text-sm text-[#101B2D]">
              <div className="text-xs font-semibold text-[#5579A6] mb-1">Original Complaint</div>
              {selected.original_text}
            </div>

            <ExplainableAICard grievance={selected} />

            <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 space-y-3">
              <div className="text-sm font-bold text-[#101B2D]">Update Status / Reassign</div>
              <textarea
                rows={2}
                value={remarks}
                onChange={(e) => setRemarks(e.target.value)}
                placeholder="Add field inspection or resolution remarks..."
                className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm"
              />
              <div className="flex flex-wrap gap-3 items-center justify-between">
                <div className="flex items-center gap-2">
                  <select
                    value={nextStatus}
                    onChange={(e) => setNextStatus(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm bg-white"
                  >
                    <option value="IN_PROGRESS">IN PROGRESS</option>
                    <option value="RESOLVED">RESOLVED</option>
                    <option value="ESCALATED">ESCALATED</option>
                    <option value="REJECTED">REJECTED</option>
                  </select>
                  <button
                    disabled={saving}
                    onClick={handleStatusSave}
                    className="px-4 py-2 rounded-lg bg-[#21A6A0] hover:bg-[#1B8E89] text-white text-xs font-semibold"
                  >
                    Save Status
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <select
                    value={reassignDeptId}
                    onChange={(e) => setReassignDeptId(Number(e.target.value))}
                    className="px-3 py-2 rounded-lg border border-[#E7EBF0] text-sm bg-white"
                  >
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                  <button
                    disabled={saving}
                    onClick={handleReassign}
                    className="px-4 py-2 rounded-lg bg-[#243449] hover:bg-[#101B2D] text-white text-xs font-semibold"
                  >
                    Reassign Dept
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

