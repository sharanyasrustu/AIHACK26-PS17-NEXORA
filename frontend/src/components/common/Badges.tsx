import React from "react";

const PRIORITY_STYLES: Record<string, string> = {
  CRITICAL: "bg-red-50 text-red-700 border-red-200",
  HIGH: "bg-amber-50 text-amber-800 border-amber-200",
  MEDIUM: "bg-sky-50 text-sky-800 border-sky-200",
  LOW: "bg-slate-100 text-slate-700 border-slate-200",
};

const STATUS_STYLES: Record<string, string> = {
  SUBMITTED: "bg-slate-100 text-slate-700 border-slate-200",
  AI_ANALYSIS: "bg-indigo-50 text-indigo-700 border-indigo-200",
  PENDING_VERIFICATION: "bg-amber-50 text-amber-800 border-amber-200",
  ASSIGNED: "bg-blue-50 text-blue-800 border-blue-200",
  IN_PROGRESS: "bg-teal-50 text-teal-800 border-teal-200",
  REASSIGNED: "bg-purple-50 text-purple-800 border-purple-200",
  ESCALATED: "bg-red-50 text-red-700 border-red-200",
  RESOLVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  REOPENED: "bg-orange-50 text-orange-800 border-orange-200",
  REJECTED: "bg-zinc-100 text-zinc-700 border-zinc-300",
};

export function PriorityBadge({ priority }: { priority: string }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
        PRIORITY_STYLES[priority] || PRIORITY_STYLES.MEDIUM
      }`}
    >
      {priority}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${
        STATUS_STYLES[status] || STATUS_STYLES.SUBMITTED
      }`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

export function LanguageBadge({ lang, codeMixed }: { lang: string; codeMixed?: boolean }) {
  const label =
    lang === "te"
      ? "Telugu (తెలుగు)"
      : lang === "te-translit"
      ? "Telugu (Transliterated)"
      : lang === "te-en"
      ? "Telugu-English Code-Mixed"
      : lang === "unclear" || lang === "other"
      ? "Clarification Needed"
      : "English";
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-medium bg-[#E7EBF0] text-[#243449] border border-[#D4DBE4]">
      <span>{label}</span>
      {codeMixed && <span className="text-[#21A6A0] font-semibold">• Bilingual</span>}
    </span>
  );
}

