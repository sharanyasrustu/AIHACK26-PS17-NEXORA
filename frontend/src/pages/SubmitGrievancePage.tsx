import React, { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Loader2, Paperclip, Send, Sparkles } from "lucide-react";
import { api } from "../services/api";
import type { Grievance } from "../types";
import { ExplainableAICard } from "../components/grievance/ExplainableAICard";
import { PriorityBadge, StatusBadge } from "../components/common/Badges";
import {
  ComplaintLocationPicker,
  type ComplaintLocationValue,
} from "../components/geotrack/ComplaintLocationPicker";

const SAMPLE_INPUTS = [
  {
    label: "English (Water)",
    district: "Hyderabad",
    mandal: "Serilingampally",
    locality: "Madhapur Phase 2",
    subject: "No drinking water supply in our street",
    description: "There is no drinking water supply in our street for three days.",
    lang: "en" as const,
  },
  {
    label: "Telugu (తెలుగు)",
    district: "Rangareddy",
    mandal: "Rajendranagar",
    locality: "Attapur Main Road",
    subject: "తాగునీరు రావడం లేదు",
    description: "మా వీధిలో మూడు రోజులుగా తాగునీరు రావడం లేదు. దయచేసి వెంటనే పరిష్కరించండి.",
    lang: "te" as const,
  },
  {
    label: "Tanglish (Water Leak)",
    district: "Vijayawada",
    mandal: "Vijayawada Central",
    locality: "Benz Circle Main Road",
    subject: "Main road daggara water pipe leak",
    description: "Maa street main road daggara water pipe leak avutundi, please solve cheyyandi.",
    lang: "te" as const,
  },
  {
    label: "Tanglish (Streetlights)",
    district: "Medchal",
    mandal: "Malkajgiri",
    locality: "Neredmet Crossroads",
    subject: "Street lights work avvatledu",
    description: "Street lights work avvatledu, night time lo chala problem avutundi.",
    lang: "en" as const,
  },
];

export function SubmitGrievancePage() {
  const [citizenName, setCitizenName] = useState("");
  const [citizenContact, setCitizenContact] = useState("");
  const [district, setDistrict] = useState("Hyderabad");
  const [mandal, setMandal] = useState("Serilingampally");
  const [locationValue, setLocationValue] = useState<ComplaintLocationValue>({
    latitude: null,
    longitude: null,
    gpsAccuracy: null,
    locationSource: null,
    locationAddress: "",
    locality: "",
    landmark: "",
    ward: "",
  });
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [preferredLang, setPreferredLang] = useState<"en" | "te">("en");
  const [file, setFile] = useState<File | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState<Grievance | null>(null);

  const fillSample = (sample: (typeof SAMPLE_INPUTS)[number]) => {
    setDistrict(sample.district);
    setMandal(sample.mandal);
    setLocationValue((prev) => ({ ...prev, locality: sample.locality }));
    setSubject(sample.subject);
    setDescription(sample.description);
    setPreferredLang(sample.lang);
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      let result = await api.submitGrievance({
        citizen_name: citizenName || undefined,
        citizen_contact: citizenContact || undefined,
        district,
        mandal,
        locality: locationValue.locality,
        location_address: locationValue.locationAddress || undefined,
        landmark: locationValue.landmark || undefined,
        ward: locationValue.ward || undefined,
        latitude: locationValue.latitude,
        longitude: locationValue.longitude,
        gps_accuracy: locationValue.gpsAccuracy,
        location_source: locationValue.locationSource,
        subject,
        description,
        preferred_ack_language: preferredLang,
      });
      if (file) {
        result = await api.uploadAttachment(result.tracking_id, file);
      }
      setSubmitted(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit grievance.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-[#101B2D]">Submit a Citizen Grievance</h1>
          <p className="text-sm text-[#5579A6] mt-1">
            Write in English, Telugu (తెలుగు), or Telugu-English mixed text. Your original text is
            preserved verbatim.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {SAMPLE_INPUTS.map((s) => (
            <button
              key={s.label}
              type="button"
              onClick={() => fillSample(s)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-white border border-[#E7EBF0] text-[#243449] hover:border-[#21A6A0] hover:text-[#21A6A0] transition-colors"
            >
              <Sparkles className="w-3.5 h-3.5 text-[#21A6A0]" />
              {s.label}
            </button>
          ))}
        </div>
      </div>

      {submitted ? (
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-emerald-200 shadow-sm p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="w-6 h-6 text-emerald-600" />
                <div>
                  <h2 className="text-xl font-bold text-[#101B2D]">
                    Grievance Registered Successfully
                  </h2>
                  <p className="text-xs text-[#5579A6]">
                    Save your unique grievance ID for tracking updates
                  </p>
                </div>
              </div>
              <div className="text-right">
                <div className="text-xs text-[#5579A6]">Grievance Tracking ID</div>
                <div className="text-2xl font-bold text-[#21A6A0] tracking-tight">
                  {submitted.tracking_id}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 border-t border-[#E7EBF0] text-sm">
              <div>
                <span className="text-xs text-[#5579A6] block">Assigned Department</span>
                <span className="font-semibold text-[#101B2D]">
                  {submitted.assigned_department_name}
                </span>
              </div>
              <div>
                <span className="text-xs text-[#5579A6] block">Category &amp; Status</span>
                <div className="flex items-center gap-2 mt-0.5">
                  <span className="font-medium text-[#243449]">{submitted.predicted_subcategory}</span>
                  <StatusBadge status={submitted.status} />
                </div>
              </div>
              <div>
                <span className="text-xs text-[#5579A6] block">Priority</span>
                <div className="mt-0.5">
                  <PriorityBadge priority={submitted.priority} />
                </div>
              </div>
            </div>

            {submitted.latitude !== null && submitted.longitude !== null && (
              <div className="text-xs text-[#243449] bg-[#F7F8FA] px-3 py-2 rounded-lg border border-[#E7EBF0]">
                <strong>GeoTrack Coordinates Attached:</strong> {submitted.latitude},{" "}
                {submitted.longitude} ({submitted.location_source || "MAP"}
                {submitted.gps_accuracy ? `, ±${submitted.gps_accuracy}m` : ""})
              </div>
            )}

            <div className="bg-[#F7F8FA] rounded-lg border border-[#E7EBF0] p-4">
              <div className="text-xs font-semibold text-[#5579A6] mb-1">
                Official Acknowledgement ({submitted.preferred_ack_language === "te" ? "Telugu" : "English"})
              </div>
              <p className="text-sm text-[#101B2D] leading-relaxed">
                {submitted.acknowledgement_text}
              </p>
            </div>

            <div className="flex flex-wrap gap-3 pt-2">
              <Link
                to={`/track?id=${encodeURIComponent(submitted.tracking_id)}`}
                className="px-4 py-2 rounded-lg bg-[#101B2D] text-white text-sm font-semibold hover:bg-[#243449]"
              >
                Track This Grievance
              </Link>
              <button
                type="button"
                onClick={() => {
                  setSubmitted(null);
                  setSubject("");
                  setDescription("");
                  setFile(null);
                }}
                className="px-4 py-2 rounded-lg bg-white border border-[#E7EBF0] text-sm font-medium text-[#243449] hover:bg-[#F7F8FA]"
              >
                Submit Another Grievance
              </button>
            </div>
          </div>

          <ExplainableAICard grievance={submitted} />
        </div>
      ) : (
        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-xl border border-[#E7EBF0] shadow-sm p-6 space-y-5"
        >
          {error && (
            <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#243449] mb-1">
                Citizen Name (Optional)
              </label>
              <input
                type="text"
                value={citizenName}
                onChange={(e) => setCitizenName(e.target.value)}
                placeholder="Optional — kept confidential"
                className="w-full px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-sm focus:outline-none focus:border-[#21A6A0]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#243449] mb-1">
                Mobile Number or Email (Optional)
              </label>
              <input
                type="text"
                value={citizenContact}
                onChange={(e) => setCitizenContact(e.target.value)}
                placeholder="For status updates (never shown publicly)"
                className="w-full px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-sm focus:outline-none focus:border-[#21A6A0]"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#243449] mb-1">District *</label>
              <input
                type="text"
                required
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
                className="w-full px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-sm focus:outline-none focus:border-[#21A6A0]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#243449] mb-1">Mandal *</label>
              <input
                type="text"
                required
                value={mandal}
                onChange={(e) => setMandal(e.target.value)}
                className="w-full px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-sm focus:outline-none focus:border-[#21A6A0]"
              />
            </div>
          </div>

          {/* VYORA GeoTrack Complaint Location Section */}
          <ComplaintLocationPicker value={locationValue} onChange={setLocationValue} />

          <div>
            <label className="block text-xs font-semibold text-[#243449] mb-1">
              Complaint Subject *
            </label>
            <input
              type="text"
              required
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Brief summary of the issue"
              className="w-full px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-sm focus:outline-none focus:border-[#21A6A0]"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#243449] mb-1">
              Detailed Grievance Description (English / తెలుగు / Tanglish) *
            </label>
            <textarea
              required
              rows={4}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the problem, how long it has been unresolved, and nearby landmarks..."
              className="w-full px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-sm focus:outline-none focus:border-[#21A6A0]"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-center">
            <div>
              <label className="block text-xs font-semibold text-[#243449] mb-1">
                Preferred Acknowledgement Language
              </label>
              <select
                value={preferredLang}
                onChange={(e) => setPreferredLang(e.target.value as "en" | "te")}
                className="w-full px-3.5 py-2 rounded-lg border border-[#E7EBF0] text-sm bg-white focus:outline-none focus:border-[#21A6A0]"
              >
                <option value="en">English</option>
                <option value="te">Telugu (తెలుగు)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#243449] mb-1">
                Supporting Photo or Document (Optional)
              </label>
              <label className="flex items-center gap-2 px-3.5 py-2 rounded-lg border border-dashed border-[#5579A6] text-xs text-[#243449] cursor-pointer hover:bg-[#F7F8FA]">
                <Paperclip className="w-4 h-4 text-[#21A6A0]" />
                <span>{file ? file.name : "Attach PNG, JPG, or PDF (max 5 MB)"}</span>
                <input
                  type="file"
                  accept=".png,.jpg,.jpeg,.webp,.pdf,.txt"
                  className="hidden"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                />
              </label>
            </div>
          </div>

          <div className="pt-2 flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 px-6 py-2.5 rounded-lg bg-[#21A6A0] hover:bg-[#1B8E89] disabled:opacity-60 text-white font-semibold text-sm transition-colors"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Analyzing &amp; Routing...
                </>
              ) : (
                <>
                  <Send className="w-4 h-4" />
                  Submit &amp; Analyze Grievance
                </>
              )}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
