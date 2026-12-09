import type {
  AIAnalyzeResponse,
  ChatMessageItem,
  ChatProfile,
  ChatTurnResponse,
  Department,
  DepartmentAnalyticsItem,
  DuplicateMatch,
  GeoTrackAdminAnalytics,
  GeoTrackRelatedResponse,
  GeoTrackResponse,
  Grievance,
  GrievanceListResponse,
  HotspotPoint,
  OverviewAnalytics,
  PriorityDistributionItem,
  SLAOverview,
  TokenResponse,
  TrendPoint,
  User,
  VoiceTranscribeResponse,
  WeeklyReport,
} from "../types";

const API_BASE = import.meta.env.VITE_API_URL || "";

function getToken(): string | null {
  return localStorage.getItem("vyora_token");
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // keep default message
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<TokenResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: { name: string; email: string; phone?: string; password: string }) =>
    request<TokenResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () => request<User>("/api/auth/me"),

  // Departments
  getDepartments: () => request<Department[]>("/api/departments"),
  createDepartment: (payload: { code: string; name: string; description: string; subcategories: string[] }) =>
    request<Department>("/api/departments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Grievances
  submitGrievance: (payload: {
    citizen_name?: string;
    citizen_contact?: string;
    district: string;
    mandal: string;
    locality: string;
    location_address?: string;
    landmark?: string;
    ward?: string;
    latitude?: number | null;
    longitude?: number | null;
    gps_accuracy?: number | null;
    location_source?: "GPS" | "MAP" | "MANUAL" | null;
    subject: string;
    description: string;
    preferred_ack_language: "en" | "te";
  }) =>
    request<Grievance>("/api/grievances", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  uploadAttachment: (trackingId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Grievance>(`/api/grievances/${encodeURIComponent(trackingId)}/attachment`, {
      method: "POST",
      body: form,
    });
  },
  trackGrievance: (trackingId: string) =>
    request<Grievance>(`/api/grievances/track/${encodeURIComponent(trackingId.trim())}`),
  getMyGrievances: () => request<Grievance[]>("/api/grievances/my"),
  listGrievances: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<GrievanceListResponse>(`/api/grievances?${qs.toString()}`);
  },
  updateGrievanceStatus: (
    id: number,
    payload: { status: string; remarks: string; rejection_reason?: string }
  ) =>
    request<Grievance>(`/api/grievances/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  reassignGrievance: (id: number, payload: { department_id: number; remarks: string }) =>
    request<Grievance>(`/api/grievances/${id}/reassign`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // AI
  analyzePreview: (payload: {
    subject: string;
    text: string;
    district: string;
    locality: string;
    preferred_ack_language: string;
  }) =>
    request<AIAnalyzeResponse>("/api/ai/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAIMetrics: () => request<Record<string, unknown>>("/api/ai/metrics"),

  // Duplicates
  listDuplicates: (reviewStatus?: string) =>
    request<DuplicateMatch[]>(
      `/api/duplicates${reviewStatus ? `?review_status=${encodeURIComponent(reviewStatus)}` : ""}`
    ),
  reviewDuplicate: (linkId: number, reviewStatus: "CONFIRMED" | "REJECTED") =>
    request<DuplicateMatch>(`/api/duplicates/${linkId}`, {
      method: "PATCH",
      body: JSON.stringify({ review_status: reviewStatus }),
    }),

  // Analytics & SLA
  getOverview: () => request<OverviewAnalytics>("/api/analytics/overview"),
  getDeptAnalytics: () => request<DepartmentAnalyticsItem[]>("/api/analytics/departments"),
  getPriorityDist: () => request<PriorityDistributionItem[]>("/api/analytics/priorities"),
  getTrends: () => request<TrendPoint[]>("/api/analytics/trends"),
  getHotspots: (params?: { department_id?: number; priority?: string }) => {
    const qs = new URLSearchParams();
    if (params?.department_id) qs.set("department_id", String(params.department_id));
    if (params?.priority) qs.set("priority", params.priority);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<HotspotPoint[]>(`/api/analytics/hotspots${suffix}`);
  },
  getSLAOverview: () => request<SLAOverview>("/api/sla/overview"),
  getOverdueSLA: () => request<Grievance[]>("/api/sla/overdue"),
  triggerEscalation: () => request<{ escalated_count: number }>("/api/sla/escalate", { method: "POST" }),

  // Reports
  getWeeklyReport: (days = 7) => request<WeeklyReport>(`/api/reports/weekly?days=${days}`),
  downloadReport: async (format: "csv" | "pdf", days = 7) => {
    const token = getToken();
    const res = await fetch(`${API_BASE}/api/reports/export?format=${format}&days=${days}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `vyora_weekly_report.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  // Intelligence Hub & Voice
  getChatProfile: () => request<ChatProfile>("/api/chat/profile"),
  sendChatMessage: (payload: {
    message: string;
    session_id?: string | null;
    preferred_language?: "auto" | "en" | "te";
    confirm_action?: boolean;
  }) =>
    request<ChatTurnResponse>("/api/chat/message", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getChatHistory: (sessionId: string) =>
    request<ChatMessageItem[]>(`/api/chat/history?session_id=${encodeURIComponent(sessionId)}`),
  deleteChatSession: (sessionId: string) =>
    request<{ status: string }>(`/api/chat/sessions/${encodeURIComponent(sessionId)}`, {
      method: "DELETE",
    }),
  transcribeVoice: (payload: { audioBlob?: Blob | null; clientTranscript?: string }) => {
    const form = new FormData();
    if (payload.audioBlob) {
      form.append("audio", payload.audioBlob, "recording.webm");
    }
    if (payload.clientTranscript) {
      form.append("client_transcript", payload.clientTranscript);
    }
    return request<VoiceTranscribeResponse>("/api/voice/transcribe", {
      method: "POST",
      body: form,
    });
  },
  downloadProtectedUrl: async (urlPath: string, filename: string) => {
    const token = getToken();
    const res = await fetch(`${API_BASE}${urlPath}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Download failed (${res.status})`);
    const blob = await res.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(objUrl);
  },

  // VYORA GeoTrack
  getGeoTrackComplaints: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<GeoTrackResponse>(`/api/geotrack/complaints${suffix}`);
  },
  getGeoTrackRelated: (trackingId: string, radiusMeters = 500) =>
    request<GeoTrackRelatedResponse>(
      `/api/geotrack/related/${encodeURIComponent(trackingId)}?radius_meters=${radiusMeters}`
    ),
  getGeoTrackAdminAnalytics: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<GeoTrackAdminAnalytics>(`/api/geotrack/analytics${suffix}`);
  },
};

