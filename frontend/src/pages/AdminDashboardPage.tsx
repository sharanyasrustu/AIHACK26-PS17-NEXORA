import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  Check,
  Download,
  FileText,
  MapPin,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import { api } from "../services/api";
import type {
  Department,
  DepartmentAnalyticsItem,
  DuplicateMatch,
  GeoTrackAdminAnalytics,
  Grievance,
  HotspotPoint,
  OverviewAnalytics,
  PriorityDistributionItem,
  SLAOverview,
  TrendPoint,
  WeeklyReport,
} from "../types";
import { HotspotMap } from "../components/map/HotspotMap";
import { PriorityBadge, StatusBadge } from "../components/common/Badges";
import { ExplainableAICard } from "../components/grievance/ExplainableAICard";

const PRIORITY_COLORS: Record<string, string> = {
  CRITICAL: "#DC2626",
  HIGH: "#D97706",
  MEDIUM: "#5579A6",
  LOW: "#21A6A0",
};

type TabKey = "overview" | "operations" | "map" | "duplicates" | "reports";

export function AdminDashboardPage() {
  const [tab, setTab] = useState<TabKey>("overview");
  const [overview, setOverview] = useState<OverviewAnalytics | null>(null);
  const [deptStats, setDeptStats] = useState<DepartmentAnalyticsItem[]>([]);
  const [priorities, setPriorities] = useState<PriorityDistributionItem[]>([]);
  const [trends, setTrends] = useState<TrendPoint[]>([]);
  const [hotspots, setHotspots] = useState<HotspotPoint[]>([]);
  const [sla, setSla] = useState<SLAOverview | null>(null);
  const [grievances, setGrievances] = useState<Grievance[]>([]);
  const [duplicates, setDuplicates] = useState<DuplicateMatch[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [report, setReport] = useState<WeeklyReport | null>(null);
  const [aiMetrics, setAiMetrics] = useState<Record<string, any> | null>(null);

  const [mapDeptId, setMapDeptId] = useState<string>("");
  const [mapPriority, setMapPriority] = useState<string>("");
  const [mapSubcategory, setMapSubcategory] = useState<string>("");
  const [mapDateFrom, setMapDateFrom] = useState<string>("");
  const [mapDateTo, setMapDateTo] = useState<string>("");
  const [showHeatmap, setShowHeatmap] = useState<boolean>(true);
  const [geoAnalytics, setGeoAnalytics] = useState<GeoTrackAdminAnalytics | null>(null);
  const [selectedGrievance, setSelectedGrievance] = useState<Grievance | null>(null);
  const [search, setSearch] = useState("");
  const [newDeptCode, setNewDeptCode] = useState("");
  const [newDeptName, setNewDeptName] = useState("");
  const [toast, setToast] = useState<string | null>(null);

  const loadAll = async () => {
    const [ov, ds, pr, tr, hs, sl, gr, dup, depts, rep, metrics] = await Promise.all([
      api.getOverview(),
      api.getDeptAnalytics(),
      api.getPriorityDist(),
      api.getTrends(),
      api.getHotspots(),
      api.getSLAOverview(),
      api.listGrievances({ page_size: 50, search }),
      api.listDuplicates(),
      api.getDepartments(),
      api.getWeeklyReport(7),
      api.getAIMetrics(),
    ]);
    setOverview(ov);
    setDeptStats(ds);
    setPriorities(pr);
    setTrends(tr);
    setHotspots(hs);
    setSla(sl);
    setGrievances(gr.items);
    setDuplicates(dup);
    setDepartments(depts);
    setReport(rep);
    setAiMetrics(metrics);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, [search]);

  useEffect(() => {
    api
      .getHotspots({
        department_id: mapDeptId ? Number(mapDeptId) : undefined,
        priority: mapPriority || undefined,
      })
      .then(setHotspots)
      .catch(() => {});
    api
      .getGeoTrackAdminAnalytics({
        department_id: mapDeptId ? Number(mapDeptId) : undefined,
        subcategory: mapSubcategory || undefined,
        date_from: mapDateFrom || undefined,
        date_to: mapDateTo || undefined,
      })
      .then(setGeoAnalytics)
      .catch(() => {});
  }, [mapDeptId, mapPriority, mapSubcategory, mapDateFrom, mapDateTo]);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3500);
  };

  const handleEscalate = async () => {
    const res = await api.triggerEscalation();
    showToast(`Escalated ${res.escalated_count} overdue grievance(s).`);
    await loadAll();
  };

  const handleDupReview = async (linkId: number | null, status: "CONFIRMED" | "REJECTED") => {
    if (!linkId) return;
    await api.reviewDuplicate(linkId, status);
    showToast(`Duplicate link marked as ${status}.`);
    await loadAll();
  };

  const handleCreateDept = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newDeptCode || !newDeptName) return;
    await api.createDepartment({
      code: newDeptCode,
      name: newDeptName,
      description: "Administrator-configured civic department",
      subcategories: ["General Grievance"],
    });
    setNewDeptCode("");
    setNewDeptName("");
    showToast("Department created.");
    await loadAll();
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#101B2D]">
            District Administrator Intelligence Console
          </h1>
          <p className="text-sm text-[#5579A6]">
            Live grievance analytics, SLA compliance, semantic duplicate review &amp; hotspot mapping
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={handleEscalate}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#101B2D] hover:bg-[#243449] text-white text-xs font-semibold"
          >
            <RefreshCw className="w-3.5 h-3.5 text-[#21A6A0]" />
            Run SLA Escalation Check
          </button>
        </div>
      </div>

      {toast && (
        <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-xs font-medium text-teal-900">
          {toast}
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-[#E7EBF0] pb-2">
        {(
          [
            ["overview", "Analytics & AI Metrics"],
            ["operations", "Grievance & SLA Table"],
            ["map", "Geographical Hotspots"],
            ["duplicates", `Duplicates & Taxonomy (${duplicates.length})`],
            ["reports", "Weekly Report & Export"],
          ] as [TabKey, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold transition-colors ${
              tab === key
                ? "bg-[#101B2D] text-white"
                : "bg-white text-[#243449] border border-[#E7EBF0] hover:bg-[#F7F8FA]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: OVERVIEW & CHARTS */}
      {tab === "overview" && overview && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            {[
              { label: "Total Grievances", value: overview.total_grievances },
              { label: "In Progress / Escalated", value: overview.in_progress },
              { label: "Resolved", value: overview.resolved },
              { label: "Critical Priority", value: overview.critical_count, accent: "text-red-600" },
              { label: "Overdue SLA", value: overview.overdue_count, accent: "text-amber-700" },
              { label: "SLA Compliance", value: `${overview.sla_compliance_rate}%`, accent: "text-[#21A6A0]" },
              { label: "Duplicates Detected", value: overview.duplicates_detected },
              {
                label: "Avg Resolution (hrs)",
                value: overview.avg_resolution_hours ?? "N/A",
              },
            ].map((kpi) => (
              <div
                key={kpi.label}
                className="bg-white rounded-xl border border-[#E7EBF0] p-4 shadow-sm"
              >
                <div className="text-xs text-[#5579A6] font-medium">{kpi.label}</div>
                <div className={`text-2xl font-bold mt-1 ${kpi.accent || "text-[#101B2D]"}`}>
                  {kpi.value}
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 bg-white rounded-xl border border-[#E7EBF0] p-5 shadow-sm">
              <h3 className="text-sm font-bold text-[#101B2D] mb-4">
                Department-wise Grievance Load &amp; Resolution
              </h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={deptStats}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                    <XAxis dataKey="department_code" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="total" name="Total" fill="#101B2D" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="resolved" name="Resolved" fill="#21A6A0" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="overdue" name="Overdue" fill="#DC2626" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-5 bg-white rounded-xl border border-[#E7EBF0] p-5 shadow-sm">
              <h3 className="text-sm font-bold text-[#101B2D] mb-4">Priority Distribution</h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={priorities}
                      dataKey="count"
                      nameKey="priority"
                      cx="50%"
                      cy="50%"
                      outerRadius={90}
                      label
                    >
                      {priorities.map((entry) => (
                        <Cell
                          key={entry.priority}
                          fill={PRIORITY_COLORS[entry.priority] || "#5579A6"}
                        />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 bg-white rounded-xl border border-[#E7EBF0] p-5 shadow-sm">
              <h3 className="text-sm font-bold text-[#101B2D] mb-4">
                Daily Submission &amp; Resolution Trend
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trends}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E7EBF0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line type="monotone" dataKey="submitted" stroke="#101B2D" strokeWidth={2} />
                    <Line type="monotone" dataKey="resolved" stroke="#21A6A0" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-5 bg-white rounded-xl border border-[#E7EBF0] p-5 shadow-sm space-y-3">
              <h3 className="text-sm font-bold text-[#101B2D]">
                Measured AI Model &amp; Routing Metrics
              </h3>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                  <div className="text-[#5579A6]">Auto-Routed Cases</div>
                  <div className="text-lg font-bold text-[#101B2D]">
                    {overview.auto_routed_count} / {overview.total_grievances}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                  <div className="text-[#5579A6]">Manual Verification</div>
                  <div className="text-lg font-bold text-[#101B2D]">
                    {overview.manual_verification_pct}%
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                  <div className="text-[#5579A6]">Classifier Macro-F1</div>
                  <div className="text-lg font-bold text-[#21A6A0]">
                    {aiMetrics?.classifier_metrics?.macro_f1 ?? "Pending train"}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
                  <div className="text-[#5579A6]">Duplicate Precision</div>
                  <div className="text-lg font-bold text-[#21A6A0]">
                    {aiMetrics?.duplicate_metrics?.precision ?? "Pending eval"}
                  </div>
                </div>
              </div>
              {aiMetrics?.embedding_backend && (
                <div className="text-[11px] text-[#5579A6]">
                  Embedding Backend: <span className="font-mono">{aiMetrics.embedding_backend}</span>
                </div>
              )}
              {sla && (
                <div className="text-[11px] text-[#5579A6] pt-2 border-t border-[#E7EBF0]">
                  {sla.demo_policy_note}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: OPERATIONS TABLE */}
      {tab === "operations" && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 flex flex-wrap gap-3 items-center justify-between">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search tracking ID, subject, locality, district..."
              className="flex-1 min-w-[240px] px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-sm"
            />
            {sla && (
              <div className="text-xs text-[#5579A6]">
                Overdue: <strong className="text-red-600">{sla.overdue}</strong> • Approaching:{" "}
                <strong className="text-amber-700">{sla.approaching_deadline}</strong>
              </div>
            )}
          </div>

          <div className="bg-white rounded-xl border border-[#E7EBF0] shadow-sm overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-[#F7F8FA] border-b border-[#E7EBF0] text-xs font-semibold text-[#5579A6]">
                <tr>
                  <th className="px-4 py-3">ID</th>
                  <th className="px-4 py-3">Subject &amp; Locality</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">SLA</th>
                  <th className="px-4 py-3 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E7EBF0]">
                {grievances.map((g) => (
                  <tr key={g.id} className="hover:bg-[#F7F8FA]">
                    <td className="px-4 py-3 font-semibold text-[#21A6A0] whitespace-nowrap">
                      {g.tracking_id}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-[#101B2D]">{g.subject}</div>
                      <div className="text-xs text-[#5579A6]">
                        {g.locality}, {g.district}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-[#243449]">
                      {g.assigned_department_name}
                    </td>
                    <td className="px-4 py-3">
                      <PriorityBadge priority={g.priority} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={g.status} />
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {g.is_overdue && g.status !== "RESOLVED" ? (
                        <span className="text-red-600 font-semibold">Overdue</span>
                      ) : (
                        <span>
                          {g.status === "RESOLVED"
                            ? "Closed"
                            : `${g.time_remaining_hours ?? "—"}h`}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => setSelectedGrievance(g)}
                        className="px-3 py-1 rounded-lg bg-[#101B2D] text-white text-xs font-medium"
                      >
                        Details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: GEOGRAPHICAL HOTSPOT & LOCATION ANALYTICS */}
      {tab === "map" && (
        <div className="space-y-5">
          {geoAnalytics && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 shadow-sm">
                <div className="text-xs text-[#5579A6]">With Location Data</div>
                <div className="text-2xl font-bold text-[#21A6A0] mt-1">
                  {geoAnalytics.with_location_count}
                </div>
              </div>
              <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 shadow-sm">
                <div className="text-xs text-[#5579A6]">Without Location Data</div>
                <div className="text-2xl font-bold text-amber-700 mt-1">
                  {geoAnalytics.without_location_count}
                </div>
              </div>
              <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 shadow-sm">
                <div className="text-xs text-[#5579A6]">Geo Coverage Rate</div>
                <div className="text-2xl font-bold text-[#101B2D] mt-1">
                  {geoAnalytics.location_coverage_pct}%
                </div>
              </div>
              <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 shadow-sm">
                <div className="text-xs text-[#5579A6]">Recurring Locations</div>
                <div className="text-2xl font-bold text-[#101B2D] mt-1">
                  {geoAnalytics.recurring_locations.length}
                </div>
              </div>
            </div>
          )}

          <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 flex flex-wrap gap-3 items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#101B2D]">
              <MapPin className="w-4 h-4 text-[#21A6A0]" />
              <span>VYORA GeoTrack — District Location Analytics &amp; Heatmap</span>
            </div>
            <div className="flex flex-wrap gap-2 items-center text-xs">
              <select
                value={mapDeptId}
                onChange={(e) => setMapDeptId(e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-[#E7EBF0] bg-white"
              >
                <option value="">All Departments</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                value={mapSubcategory}
                onChange={(e) => setMapSubcategory(e.target.value)}
                placeholder="Category (e.g., leakage)"
                className="px-3 py-1.5 rounded-lg border border-[#E7EBF0]"
              />
              <select
                value={mapPriority}
                onChange={(e) => setMapPriority(e.target.value)}
                className="px-3 py-1.5 rounded-lg border border-[#E7EBF0] bg-white"
              >
                <option value="">All Priorities</option>
                <option value="CRITICAL">CRITICAL</option>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
              <input
                type="date"
                value={mapDateFrom}
                onChange={(e) => setMapDateFrom(e.target.value)}
                className="px-2.5 py-1.5 rounded-lg border border-[#E7EBF0]"
                title="From Date"
              />
              <input
                type="date"
                value={mapDateTo}
                onChange={(e) => setMapDateTo(e.target.value)}
                className="px-2.5 py-1.5 rounded-lg border border-[#E7EBF0]"
                title="To Date"
              />
              <label className="inline-flex items-center gap-1.5 px-2 font-medium text-[#243449]">
                <input
                  type="checkbox"
                  checked={showHeatmap}
                  onChange={(e) => setShowHeatmap(e.target.checked)}
                />
                Heatmap Layer
              </label>
            </div>
          </div>

          <HotspotMap
            hotspots={hotspots}
            heatmapPoints={showHeatmap ? geoAnalytics?.heatmap_points || [] : []}
          />

          {geoAnalytics && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 text-xs">
              <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 space-y-3">
                <h3 className="text-sm font-bold text-[#101B2D]">
                  High-Density &amp; Recurring Complaint Areas
                </h3>
                <div className="space-y-2 max-h-64 overflow-y-auto">
                  {geoAnalytics.high_density_areas.map((a) => (
                    <div
                      key={`${a.district}-${a.locality}`}
                      className="flex items-center justify-between p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]"
                    >
                      <div>
                        <div className="font-semibold text-[#101B2D]">{a.locality}</div>
                        <div className="text-[#5579A6]">
                          {a.district} • Top Dept: {a.top_department}
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="font-bold text-[#101B2D]">{a.count} cases</div>
                        <div className="text-red-600 font-semibold">{a.critical_count} critical</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 space-y-3">
                <h3 className="text-sm font-bold text-[#101B2D]">
                  Department Geographical Coverage
                </h3>
                <div className="overflow-x-auto max-h-64">
                  <table className="w-full text-left">
                    <thead className="bg-[#F7F8FA] text-[#5579A6] border-b border-[#E7EBF0]">
                      <tr>
                        <th className="px-2.5 py-2">Department</th>
                        <th className="px-2.5 py-2">Total</th>
                        <th className="px-2.5 py-2">Mapped</th>
                        <th className="px-2.5 py-2">Unmapped</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E7EBF0]">
                      {geoAnalytics.department_geo_distribution.map((d) => (
                        <tr key={d.department_id}>
                          <td className="px-2.5 py-2 font-medium text-[#101B2D]">
                            {d.department_name}
                          </td>
                          <td className="px-2.5 py-2">{d.total}</td>
                          <td className="px-2.5 py-2 text-[#21A6A0] font-semibold">
                            {d.with_location}
                          </td>
                          <td className="px-2.5 py-2 text-amber-700">{d.without_location}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 4: DUPLICATES & TAXONOMY */}
      {tab === "duplicates" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 bg-white rounded-xl border border-[#E7EBF0] p-5 space-y-4">
            <h3 className="text-sm font-bold text-[#101B2D]">
              Semantic Duplicate Review Queue
            </h3>
            {duplicates.length === 0 ? (
              <p className="text-xs text-[#5579A6]">No duplicate links detected yet.</p>
            ) : (
              <div className="space-y-3">
                {duplicates.map((d) => (
                  <div
                    key={`${d.link_id}-${d.matched_grievance_id}`}
                    className="p-3.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0] flex flex-wrap items-center justify-between gap-3 text-xs"
                  >
                    <div>
                      <div className="font-semibold text-[#101B2D]">
                        Matched: {d.matched_tracking_id} — {d.matched_subject}
                      </div>
                      <div className="text-[#5579A6] mt-0.5">
                        Locality: {d.matched_locality} • Similarity:{" "}
                        <strong>{Math.round(d.semantic_similarity * 100)}%</strong> • Likelihood:{" "}
                        <strong>{d.likelihood}</strong> • Review:{" "}
                        <span className="font-semibold">{d.review_status}</span>
                      </div>
                    </div>
                    {d.review_status === "PENDING" && (
                      <div className="flex gap-2">
                        <button
                          onClick={() => handleDupReview(d.link_id, "CONFIRMED")}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white font-semibold"
                        >
                          <Check className="w-3.5 h-3.5" /> Confirm
                        </button>
                        <button
                          onClick={() => handleDupReview(d.link_id, "REJECTED")}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-zinc-600 text-white font-semibold"
                        >
                          <X className="w-3.5 h-3.5" /> Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="lg:col-span-5 bg-white rounded-xl border border-[#E7EBF0] p-5 space-y-4">
            <h3 className="text-sm font-bold text-[#101B2D]">Add Civic Department</h3>
            <form onSubmit={handleCreateDept} className="space-y-3 text-xs">
              <input
                type="text"
                required
                value={newDeptCode}
                onChange={(e) => setNewDeptCode(e.target.value)}
                placeholder="Department Code (e.g., HOUSING)"
                className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0]"
              />
              <input
                type="text"
                required
                value={newDeptName}
                onChange={(e) => setNewDeptName(e.target.value)}
                placeholder="Department Name"
                className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0]"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#21A6A0] text-white font-semibold"
              >
                <Plus className="w-4 h-4" />
                Add Department
              </button>
            </form>
            <div className="pt-3 border-t border-[#E7EBF0] text-xs space-y-1.5 max-h-60 overflow-y-auto">
              {departments.map((dept) => (
                <div key={dept.id} className="flex justify-between py-1">
                  <span className="font-medium text-[#101B2D]">{dept.name}</span>
                  <span className="text-[#5579A6]">{dept.subcategories.length} subcategories</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: WEEKLY REPORT & EXPORTS */}
      {tab === "reports" && report && (
        <div className="bg-white rounded-xl border border-[#E7EBF0] p-6 space-y-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E7EBF0] pb-4">
            <div className="flex items-center gap-2.5">
              <FileText className="w-5 h-5 text-[#21A6A0]" />
              <div>
                <h3 className="text-base font-bold text-[#101B2D]">
                  Weekly Automated Administrative Report
                </h3>
                <p className="text-xs text-[#5579A6]">
                  Generated directly from live database grievances (last 7 days)
                </p>
              </div>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => api.downloadReport("csv", 7)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-xs font-semibold text-[#101B2D] hover:bg-[#F7F8FA]"
              >
                <Download className="w-3.5 h-3.5 text-[#21A6A0]" />
                Export CSV
              </button>
              <button
                onClick={() => api.downloadReport("pdf", 7)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#101B2D] text-white text-xs font-semibold hover:bg-[#243449]"
              >
                <Download className="w-3.5 h-3.5 text-[#21A6A0]" />
                Export PDF
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
            <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
              <div className="text-xs text-[#5579A6]">Weekly Total</div>
              <div className="text-xl font-bold">{report.total_grievances}</div>
            </div>
            <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
              <div className="text-xs text-[#5579A6]">Resolution Rate</div>
              <div className="text-xl font-bold text-[#21A6A0]">{report.resolution_rate}%</div>
            </div>
            <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
              <div className="text-xs text-[#5579A6]">SLA Violations</div>
              <div className="text-xl font-bold text-red-600">{report.sla_violations}</div>
            </div>
            <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
              <div className="text-xs text-[#5579A6]">Duplicates Clustered</div>
              <div className="text-xl font-bold">{report.duplicates_detected}</div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs">
            <div className="space-y-2">
              <div className="font-bold text-[#101B2D] text-sm">Top Recurring Problems</div>
              {report.top_recurring_problems.map((p) => (
                <div
                  key={`${p.department_name}-${p.subcategory}`}
                  className="flex justify-between p-2.5 rounded bg-[#F7F8FA] border border-[#E7EBF0]"
                >
                  <span>
                    <strong>{p.subcategory}</strong> ({p.department_name})
                  </span>
                  <span className="font-bold">{p.count}</span>
                </div>
              ))}
            </div>

            <div className="space-y-2">
              <div className="font-bold text-[#101B2D] text-sm">
                Actionable Recommendations for Officials
              </div>
              {report.recommendations.map((rec, i) => (
                <div
                  key={i}
                  className="flex items-start gap-2 p-2.5 rounded bg-amber-50/60 border border-amber-200 text-[#101B2D]"
                >
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <span>{rec}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Inspect Modal */}
      {selectedGrievance && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-[#F7F8FA] rounded-xl max-w-3xl w-full max-h-[90vh] overflow-y-auto p-6 space-y-4 shadow-xl">
            <div className="flex items-start justify-between">
              <div>
                <div className="text-xs font-semibold text-[#21A6A0]">
                  {selectedGrievance.tracking_id}
                </div>
                <h2 className="text-lg font-bold text-[#101B2D]">{selectedGrievance.subject}</h2>
              </div>
              <button
                onClick={() => setSelectedGrievance(null)}
                className="p-1.5 rounded-lg hover:bg-[#E7EBF0]"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 text-sm">
              {selectedGrievance.original_text}
            </div>
            <ExplainableAICard grievance={selectedGrievance} />
          </div>
        </div>
      )}
    </div>
  );
}

