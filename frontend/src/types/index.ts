export type UserRole = "CITIZEN" | "OFFICER" | "ADMIN";

export interface User {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  department_id: number | null;
  department_name: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Subcategory {
  id: number;
  name: string;
  default_priority: string;
}

export interface SLAPolicy {
  id: number;
  priority: string;
  response_hours: number;
  resolution_hours: number;
  is_demo_policy: boolean;
}

export interface Department {
  id: number;
  code: string;
  name: string;
  description: string;
  is_active: boolean;
  subcategories: Subcategory[];
  sla_policies: SLAPolicy[];
}

export interface GrievanceHistory {
  id: number;
  from_status: string | null;
  to_status: string;
  remarks: string;
  created_at: string;
}

export interface DuplicateMatch {
  link_id: number | null;
  matched_grievance_id: number;
  matched_tracking_id: string;
  matched_subject: string;
  matched_locality: string;
  matched_department: string | null;
  semantic_similarity: number;
  location_match: boolean;
  category_match: boolean;
  likelihood: string;
  review_status: string;
}

export interface Grievance {
  id: number;
  tracking_id: string;
  district: string;
  mandal: string;
  locality: string;
  location_address?: string | null;
  landmark?: string | null;
  ward?: string | null;
  latitude: number | null;
  longitude: number | null;
  gps_accuracy?: number | null;
  location_source?: "GPS" | "MAP" | "MANUAL" | null;
  subject: string;
  original_text: string;
  detected_language: string;
  is_code_mixed: boolean;
  preferred_ack_language: string;
  acknowledgement_text: string;
  attachment_path: string | null;
  assigned_department_id: number | null;
  assigned_department_name: string | null;
  assigned_officer_id: number | null;
  assigned_officer_name: string | null;
  predicted_subcategory: string;
  classification_confidence: number;
  manual_verification_required: boolean;
  priority: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  urgency_score: number;
  urgency_reason: string;
  important_keywords: string[];
  routing_explanation: string;
  status: string;
  rejection_reason: string | null;
  created_at: string;
  assigned_at: string | null;
  sla_deadline: string | null;
  resolved_at: string | null;
  time_remaining_hours: number | null;
  is_overdue: boolean;
  similar_grievances: DuplicateMatch[];
  history: GrievanceHistory[];
}

export interface GrievanceListResponse {
  total: number;
  page: number;
  page_size: number;
  items: Grievance[];
}

export interface OverviewAnalytics {
  total_grievances: number;
  newly_submitted: number;
  in_progress: number;
  resolved: number;
  critical_count: number;
  overdue_count: number;
  pending_verification_count: number;
  avg_resolution_hours: number | null;
  duplicates_detected: number;
  auto_routed_count: number;
  manual_verification_pct: number;
  sla_compliance_rate: number;
}

export interface DepartmentAnalyticsItem {
  department_id: number;
  department_code: string;
  department_name: string;
  total: number;
  resolved: number;
  overdue: number;
  critical: number;
  sla_compliance_rate: number;
}

export interface PriorityDistributionItem {
  priority: string;
  count: number;
}

export interface TrendPoint {
  date: string;
  submitted: number;
  resolved: number;
}

export interface HotspotPoint {
  district: string;
  mandal: string;
  locality: string;
  latitude: number;
  longitude: number;
  count: number;
  critical_count: number;
  top_department: string;
  top_priority: string;
}

export interface SLAOverview {
  total_active: number;
  approaching_deadline: number;
  overdue: number;
  escalated: number;
  compliance_rate: number;
  demo_policy_note: string;
}

export interface WeeklyReport {
  generated_at: string;
  period_start: string;
  period_end: string;
  total_grievances: number;
  resolved_count: number;
  resolution_rate: number;
  avg_resolution_hours: number | null;
  sla_violations: number;
  duplicates_detected: number;
  department_distribution: Record<string, number>;
  top_recurring_problems: { department_name: string; subcategory: string; count: number }[];
  critical_unresolved_ids: string[];
  emerging_hotspots: { district: string; locality: string; count: number; critical_count: number }[];
  recommendations: string[];
}

export interface AIAnalyzeResponse {
  detected_language: string;
  is_code_mixed: boolean;
  normalized_text: string;
  classification: {
    department_code: string;
    department_name: string;
    subcategory: string;
    confidence: number;
    manual_verification_required: boolean;
    important_keywords: string[];
    explanation: string;
    embedding_backend: string;
  };
  urgency: {
    priority: string;
    urgency_score: number;
    urgency_reason: string;
    recommended_response_hours: number;
    emergency_disclaimer: string;
  };
  duplicates: DuplicateMatch[];
  acknowledgement_en: string;
  acknowledgement_te: string;
}

export interface ChatProfile {
  assistant_name: string;
  assistant_role: string;
  greeting: string;
  suggested_queries: string[];
  capabilities: string[];
}

export interface ChatStructuredPayload {
  answer_summary?: string;
  response_language?: string;
  language_confidence?: number;
  tts_segments?: { text: string; language: string; bcp47_lang: string }[];
  total_count?: number;
  department?: string;
  date_range_applied?: { label: string; start?: string; end?: string };
  summary_cards?: { label: string; value: string | number }[];
  status_distribution?: Record<string, number>;
  priority_distribution?: Record<string, number>;
  table_rows?: Record<string, any>[];
  chart_type?: "bar" | "line";
  chart_title?: string;
  chart_data?: Record<string, any>[];
  recommendations?: string[];
  report_downloads?: { label: string; url: string; format: string }[];
  pending_confirmation?: {
    action_type: string;
    title: string;
    summary: string;
    target_id?: string;
  };
  xai_notes?: string;
  data_limitation_note?: string;
}

export interface ChatMessageItem {
  message_id: number;
  sender: "user" | "assistant";
  message_text: string;
  detected_language: string;
  intent?: string | null;
  structured_payload?: ChatStructuredPayload | null;
  created_at: string;
}

export interface ChatTurnResponse {
  session_id: string;
  assistant_name: string;
  assistant_role: string;
  greeting?: string;
  suggested_queries: string[];
  user_message: ChatMessageItem;
  assistant_message: ChatMessageItem;
}

export interface VoiceTranscribeResponse {
  interaction_id: number;
  transcription: string;
  normalized_text: string;
  detected_language: string;
  response_language: string;
  language_confidence: number;
  needs_clarification: boolean;
  is_code_mixed: boolean;
  stt_backend: string;
  processing_status: string;
  warning?: string | null;
}

export interface GeoTrackItem {
  id: number;
  tracking_id: string;
  subject: string;
  department_id: number | null;
  department_name: string;
  department_code: string | null;
  subcategory: string;
  priority: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  status: string;
  district: string;
  mandal: string;
  locality: string;
  location_address: string | null;
  landmark: string | null;
  ward: string | null;
  latitude: number | null;
  longitude: number | null;
  gps_accuracy: number | null;
  location_source: string | null;
  created_at: string;
  related_tracking_ids: string[];
  relationship?: string;
  distance_meters?: number;
  semantic_similarity?: number;
}

export interface GeoTrackResponse {
  summary: {
    total: number;
    with_location: number;
    without_location: number;
  };
  mapped_complaints: GeoTrackItem[];
  unmapped_complaints: GeoTrackItem[];
}

export interface GeoTrackRelatedResponse {
  target: GeoTrackItem;
  linked_duplicates: GeoTrackItem[];
  nearby_complaints: GeoTrackItem[];
  proximity_disclaimer: string;
}

export interface GeoTrackAdminAnalytics {
  total_complaints: number;
  with_location_count: number;
  without_location_count: number;
  location_coverage_pct: number;
  locality_distribution: {
    district: string;
    locality: string;
    total: number;
    with_location: number;
    critical: number;
  }[];
  department_geo_distribution: {
    department_id: number;
    department_code: string;
    department_name: string;
    total: number;
    with_location: number;
    without_location: number;
  }[];
  high_density_areas: {
    district: string;
    locality: string;
    latitude: number;
    longitude: number;
    count: number;
    critical_count: number;
    top_department: string;
  }[];
  recurring_locations: {
    district: string;
    locality: string;
    latitude: number;
    longitude: number;
    count: number;
    critical_count: number;
    top_department: string;
  }[];
  heatmap_points: {
    tracking_id: string;
    latitude: number;
    longitude: number;
    intensity: number;
    priority: string;
    locality: string;
    department_name: string;
  }[];
}


