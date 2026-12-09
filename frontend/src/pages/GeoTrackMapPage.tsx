import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  Check,
  Copy,
  ExternalLink,
  Layers,
  MapPin,
  Navigation,
  Search,
  ZoomIn,
} from "lucide-react";
import { api } from "../services/api";
import { useAuth } from "../context/AuthContext";
import type {
  Department,
  GeoTrackItem,
  GeoTrackRelatedResponse,
} from "../types";
import { PriorityBadge, StatusBadge } from "../components/common/Badges";

const PRIORITY_PIN_COLORS: Record<string, string> = {
  CRITICAL: "#DC2626",
  HIGH: "#D97706",
  MEDIUM: "#5579A6",
  LOW: "#21A6A0",
};

function createPriorityPin(priority: string, highlighted = false): L.DivIcon {
  const color = PRIORITY_PIN_COLORS[priority] || "#21A6A0";
  const ring = highlighted ? "0 0 0 4px rgba(33,166,160,0.45)," : "";
  return L.divIcon({
    className: "vyora-geotrack-marker",
    html: `<div style="width:22px;height:22px;border-radius:50% 50% 50% 0;background:${color};transform:rotate(-45deg);border:2.5px solid #101B2D;box-shadow:${ring}0 2px 5px rgba(0,0,0,0.35);"></div>`,
    iconSize: [22, 22],
    iconAnchor: [11, 22],
  });
}

export function GeoTrackMapPage() {
  const { user } = useAuth();
  const [departments, setDepartments] = useState<Department[]>([]);
  const [mapped, setMapped] = useState<GeoTrackItem[]>([]);
  const [unmapped, setUnmapped] = useState<GeoTrackItem[]>([]);
  const [summary, setSummary] = useState({ total: 0, with_location: 0, without_location: 0 });

  // Filters
  const [departmentId, setDepartmentId] = useState("");
  const [subcategory, setSubcategory] = useState("");
  const [priority, setPriority] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [locality, setLocality] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [search, setSearch] = useState("");

  // Selected complaint & related incidents
  const [selected, setSelected] = useState<GeoTrackItem | null>(null);
  const [related, setRelated] = useState<GeoTrackRelatedResponse | null>(null);
  const [showRelatedOnMap, setShowRelatedOnMap] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markersLayerRef = useRef<L.LayerGroup | null>(null);
  const relatedLayerRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    api.getDepartments().then(setDepartments).catch(() => {});
  }, []);

  const loadGeoTrack = async () => {
    const res = await api.getGeoTrackComplaints({
      department_id: departmentId || undefined,
      subcategory: subcategory || undefined,
      priority: priority || undefined,
      status_filter: statusFilter || undefined,
      locality: locality || undefined,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      search: search || undefined,
    });
    setMapped(res.mapped_complaints);
    setUnmapped(res.unmapped_complaints);
    setSummary(res.summary);
  };

  useEffect(() => {
    loadGeoTrack().catch(() => {});
  }, [departmentId, subcategory, priority, statusFilter, locality, dateFrom, dateTo, search]);

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current).setView([17.385, 78.4867], 7);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);
    markersLayerRef.current = L.layerGroup().addTo(map);
    relatedLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      markersLayerRef.current = null;
      relatedLayerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layer = markersLayerRef.current;
    if (!map || !layer) return;

    layer.clearLayers();
    const bounds: [number, number][] = [];

    mapped.forEach((item) => {
      if (item.latitude === null || item.longitude === null) return;
      const isSelected = selected?.tracking_id === item.tracking_id;
      const marker = L.marker([item.latitude, item.longitude], {
        icon: createPriorityPin(item.priority, isSelected),
      });

      marker.bindTooltip(
        `${item.tracking_id} • ${item.priority} • ${item.locality}`,
        { direction: "top" }
      );
      marker.on("click", () => selectComplaint(item));
      marker.addTo(layer);
      bounds.push([item.latitude, item.longitude]);
    });

    if (bounds.length > 0 && !selected) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 });
    }
  }, [mapped, selected?.tracking_id]);

  useEffect(() => {
    const relLayer = relatedLayerRef.current;
    const map = mapRef.current;
    if (!relLayer || !map) return;

    relLayer.clearLayers();
    if (!showRelatedOnMap || !related || selected?.latitude == null || selected?.longitude == null) {
      return;
    }

    const origin: [number, number] = [selected.latitude, selected.longitude];
    const items = [...related.linked_duplicates, ...related.nearby_complaints];
    items.forEach((rel) => {
      if (rel.latitude == null || rel.longitude == null) return;
      const dest: [number, number] = [rel.latitude, rel.longitude];
      L.polyline([origin, dest], {
        color: rel.relationship === "SEMANTIC_DUPLICATE_LINK" ? "#21A6A0" : "#5579A6",
        dashArray: "5, 6",
        weight: 2,
      }).addTo(relLayer);
    });
  }, [showRelatedOnMap, related, selected]);

  const selectComplaint = (item: GeoTrackItem) => {
    setSelected(item);
    setShowRelatedOnMap(false);
    setRelated(null);
    api
      .getGeoTrackRelated(item.tracking_id)
      .then(setRelated)
      .catch(() => {});
  };

  const focusOnMap = (item: GeoTrackItem) => {
    if (mapRef.current && item.latitude !== null && item.longitude !== null) {
      mapRef.current.setView([item.latitude, item.longitude], 16, { animate: true });
    }
  };

  const copyCoords = async (item: GeoTrackItem) => {
    if (item.latitude === null || item.longitude === null) return;
    await navigator.clipboard.writeText(`${item.latitude}, ${item.longitude}`);
    setCopiedId(item.tracking_id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <MapPin className="w-6 h-6 text-[#21A6A0]" />
            <h1 className="text-2xl font-bold text-[#101B2D]">VYORA GeoTrack Map</h1>
          </div>
          <p className="text-sm text-[#5579A6]">
            Locate Every Grievance. Enable Faster Resolution.{" "}
            {user?.department_name ? `• Scoped to ${user.department_name}` : "• District-Wide View"}
          </p>
        </div>

        <div className="flex flex-wrap gap-2 text-xs">
          <div className="px-3 py-2 rounded-lg bg-white border border-[#E7EBF0]">
            Total Matching: <strong>{summary.total}</strong>
          </div>
          <div className="px-3 py-2 rounded-lg bg-teal-50 border border-teal-200 text-teal-900">
            With GPS/Map Pin: <strong>{summary.with_location}</strong>
          </div>
          <div className="px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-900">
            Without Coordinates: <strong>{summary.without_location}</strong>
          </div>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="bg-white rounded-xl border border-[#E7EBF0] p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
        <div className="relative">
          <Search className="w-4 h-4 text-[#5579A6] absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ID, locality, address..."
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-[#E7EBF0]"
          />
        </div>

        {user?.role === "ADMIN" ? (
          <select
            value={departmentId}
            onChange={(e) => setDepartmentId(e.target.value)}
            className="px-3 py-2 rounded-lg border border-[#E7EBF0] bg-white"
          >
            <option value="">All Departments</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        ) : (
          <input
            type="text"
            value={subcategory}
            onChange={(e) => setSubcategory(e.target.value)}
            placeholder="Filter by category (e.g., Leakage)"
            className="px-3 py-2 rounded-lg border border-[#E7EBF0]"
          />
        )}

        <select
          value={priority}
          onChange={(e) => setPriority(e.target.value)}
          className="px-3 py-2 rounded-lg border border-[#E7EBF0] bg-white"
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
          className="px-3 py-2 rounded-lg border border-[#E7EBF0] bg-white"
        >
          <option value="">All Statuses</option>
          <option value="ASSIGNED">ASSIGNED</option>
          <option value="IN_PROGRESS">IN PROGRESS</option>
          <option value="ESCALATED">ESCALATED</option>
          <option value="PENDING_VERIFICATION">PENDING VERIFICATION</option>
          <option value="RESOLVED">RESOLVED</option>
        </select>

        <input
          type="text"
          value={locality}
          onChange={(e) => setLocality(e.target.value)}
          placeholder="Locality or Ward (e.g., Ward 7)"
          className="px-3 py-2 rounded-lg border border-[#E7EBF0]"
        />
        {user?.role === "ADMIN" && (
          <input
            type="text"
            value={subcategory}
            onChange={(e) => setSubcategory(e.target.value)}
            placeholder="Category / Subcategory"
            className="px-3 py-2 rounded-lg border border-[#E7EBF0]"
          />
        )}
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          className="px-3 py-2 rounded-lg border border-[#E7EBF0]"
          title="From Date"
        />
        <input
          type="date"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          className="px-3 py-2 rounded-lg border border-[#E7EBF0]"
          title="To Date"
        />
      </div>

      {/* Map + Complaint Details Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-8 space-y-3">
          <div
            ref={mapContainerRef}
            className="w-full h-[460px] rounded-xl border border-[#E7EBF0] shadow-sm overflow-hidden bg-white"
          />
          {/* Priority Legend */}
          <div className="bg-white rounded-xl border border-[#E7EBF0] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-4">
              <span className="font-semibold text-[#101B2D]">Priority Legend:</span>
              {Object.entries(PRIORITY_PIN_COLORS).map(([p, col]) => (
                <span key={p} className="inline-flex items-center gap-1.5">
                  <span
                    className="w-3 h-3 rounded-full border border-[#101B2D]"
                    style={{ backgroundColor: col }}
                  />
                  <span>{p}</span>
                </span>
              ))}
            </div>
            <span className="text-[#5579A6]">
              Only complaints with valid stored GPS/map coordinates appear on map.
            </span>
          </div>
        </div>

        {/* Complaint Info Panel */}
        <div className="lg:col-span-4 bg-white rounded-xl border border-[#E7EBF0] shadow-sm p-5 flex flex-col justify-between space-y-4">
          {selected ? (
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-2 border-b border-[#E7EBF0] pb-3">
                <div>
                  <div className="text-xs font-bold text-[#21A6A0]">{selected.tracking_id}</div>
                  <h2 className="text-base font-bold text-[#101B2D] mt-0.5">{selected.subject}</h2>
                </div>
                <PriorityBadge priority={selected.priority} />
              </div>

              <div className="space-y-2 text-xs text-[#243449]">
                <div className="flex justify-between">
                  <span className="text-[#5579A6]">Department:</span>
                  <span className="font-semibold text-right">{selected.department_name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#5579A6]">Category:</span>
                  <span className="font-semibold">{selected.subcategory}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-[#5579A6]">Status:</span>
                  <StatusBadge status={selected.status} />
                </div>
                <div className="flex justify-between">
                  <span className="text-[#5579A6]">Reported Date:</span>
                  <span>{new Date(selected.created_at).toLocaleDateString()}</span>
                </div>
                <div className="pt-2 border-t border-[#E7EBF0]">
                  <span className="text-[#5579A6] block">Locality / Address:</span>
                  <span className="font-medium text-[#101B2D]">
                    {selected.locality}, {selected.mandal}, {selected.district}
                  </span>
                  {selected.ward && <div className="text-[#5579A6]">Ward: {selected.ward}</div>}
                  {selected.location_address && (
                    <div className="text-[#243449] mt-0.5">{selected.location_address}</div>
                  )}
                  {selected.landmark && (
                    <div className="text-[#5579A6]">Landmark: {selected.landmark}</div>
                  )}
                </div>
                <div className="pt-2 border-t border-[#E7EBF0]">
                  <span className="text-[#5579A6] block">Coordinates:</span>
                  <span className="font-mono text-[#101B2D]">
                    {selected.latitude}, {selected.longitude}
                  </span>
                  {selected.location_source && (
                    <span className="ml-2 px-1.5 py-0.5 rounded bg-[#E7EBF0] text-[10px] font-semibold">
                      {selected.location_source}
                      {selected.gps_accuracy ? ` ±${selected.gps_accuracy}m` : ""}
                    </span>
                  )}
                </div>
              </div>

              {/* Action Buttons */}
              <div className="grid grid-cols-1 gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => focusOnMap(selected)}
                  className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-[#101B2D] hover:bg-[#243449] text-white text-xs font-semibold"
                >
                  <ZoomIn className="w-3.5 h-3.5 text-[#21A6A0]" />
                  View Full Location on Map
                </button>
                <button
                  type="button"
                  onClick={() => copyCoords(selected)}
                  className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-[#F7F8FA] hover:bg-[#E7EBF0] border border-[#E7EBF0] text-[#101B2D] text-xs font-semibold"
                >
                  {copiedId === selected.tracking_id ? (
                    <>
                      <Check className="w-3.5 h-3.5 text-emerald-600" /> Copied Coordinates
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5 text-[#5579A6]" /> Copy Latitude &amp; Longitude
                    </>
                  )}
                </button>
                {selected.latitude !== null && selected.longitude !== null && (
                  <a
                    href={`https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(
                      `${selected.latitude},${selected.longitude}`
                    )}`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-[#21A6A0] hover:bg-[#1B8E89] text-white text-xs font-semibold"
                  >
                    <Navigation className="w-3.5 h-3.5" />
                    Open Directions to Grievance Site
                    <ExternalLink className="w-3 h-3" />
                  </a>
                )}
                <p className="text-[10px] text-[#5579A6]">
                  External navigation locates the reported site only; VYORA does not perform live
                  officer tracking.
                </p>
              </div>

              {/* Related & Nearby Incidents */}
              {related && (related.linked_duplicates.length > 0 || related.nearby_complaints.length > 0) && (
                <div className="pt-3 border-t border-[#E7EBF0] space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-[#101B2D] flex items-center gap-1">
                      <Layers className="w-3.5 h-3.5 text-[#21A6A0]" />
                      Related &amp; Nearby Incidents (
                      {related.linked_duplicates.length + related.nearby_complaints.length})
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowRelatedOnMap(!showRelatedOnMap)}
                      className="text-[11px] font-semibold text-[#21A6A0] hover:underline"
                    >
                      {showRelatedOnMap ? "Hide links" : "View together on map"}
                    </button>
                  </div>
                  <div className="space-y-1.5 max-h-32 overflow-y-auto text-[11px]">
                    {related.linked_duplicates.map((r) => (
                      <div key={r.tracking_id} className="p-2 rounded bg-teal-50 border border-teal-200">
                        <strong>{r.tracking_id}</strong> • Linked Duplicate ({Math.round((r.semantic_similarity || 0) * 100)}%)
                      </div>
                    ))}
                    {related.nearby_complaints.map((r) => (
                      <div key={r.tracking_id} className="p-2 rounded bg-[#F7F8FA] border border-[#E7EBF0]">
                        <strong>{r.tracking_id}</strong> • {r.distance_meters}m away ({r.subject})
                      </div>
                    ))}
                  </div>
                  <p className="text-[10px] text-[#5579A6] italic">{related.proximity_disclaimer}</p>
                </div>
              )}

              <Link
                to={`/track?id=${encodeURIComponent(selected.tracking_id)}`}
                className="block text-center text-xs font-semibold text-[#5579A6] hover:text-[#101B2D]"
              >
                Open Full Grievance Timeline →
              </Link>
            </div>
          ) : (
            <div className="h-full flex flex-col items-center justify-center text-center py-12 space-y-2 text-[#5579A6]">
              <MapPin className="w-8 h-8 text-[#21A6A0]" />
              <div className="text-sm font-semibold text-[#101B2D]">
                Select a Marker on GeoTrack Map
              </div>
              <p className="text-xs max-w-xs">
                Click any priority pin to inspect grievance details, copy coordinates, view nearby
                reports, or open navigation directions.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Separate List: Complaints Without Location Data */}
      <div className="bg-white rounded-xl border border-[#E7EBF0] shadow-sm p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-amber-600" />
            <h2 className="text-sm font-bold text-[#101B2D]">
              Complaints Without Location Coordinates ({unmapped.length})
            </h2>
          </div>
          <span className="text-xs text-[#5579A6]">
            Submitted manually without GPS/map coordinates
          </span>
        </div>

        {unmapped.length === 0 ? (
          <p className="text-xs text-[#5579A6]">
            All matching complaints have stored GPS/map coordinates.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#F7F8FA] text-[#5579A6] border-b border-[#E7EBF0]">
                <tr>
                  <th className="px-3 py-2">Complaint ID</th>
                  <th className="px-3 py-2">Subject &amp; Address</th>
                  <th className="px-3 py-2">Department</th>
                  <th className="px-3 py-2">Priority</th>
                  <th className="px-3 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E7EBF0]">
                {unmapped.map((item) => (
                  <tr key={item.id}>
                    <td className="px-3 py-2 font-semibold text-[#21A6A0]">
                      <Link to={`/track?id=${encodeURIComponent(item.tracking_id)}`} className="hover:underline">
                        {item.tracking_id}
                      </Link>
                    </td>
                    <td className="px-3 py-2">
                      <div className="font-medium text-[#101B2D]">{item.subject}</div>
                      <div className="text-[#5579A6]">
                        {item.locality}, {item.district}
                        {item.location_address ? ` — ${item.location_address}` : ""}
                        {item.ward ? ` (${item.ward})` : ""}
                      </div>
                    </td>
                    <td className="px-3 py-2">{item.department_name}</td>
                    <td className="px-3 py-2">
                      <PriorityBadge priority={item.priority} />
                    </td>
                    <td className="px-3 py-2">
                      <StatusBadge status={item.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

