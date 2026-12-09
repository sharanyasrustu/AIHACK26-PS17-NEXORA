import React from "react";
import { AlertTriangle, BrainCircuit, CopyCheck, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import type { Grievance } from "../../types";
import { LanguageBadge, PriorityBadge } from "../common/Badges";

export function ExplainableAICard({ grievance }: { grievance: Grievance }) {
  const confidencePct = Math.round(grievance.classification_confidence * 1000) / 10;

  return (
    <div className="bg-white rounded-xl border border-[#E7EBF0] shadow-sm p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E7EBF0] pb-3">
        <div className="flex items-center gap-2 text-[#101B2D] font-semibold">
          <BrainCircuit className="w-5 h-5 text-[#21A6A0]" />
          <span>Explainable AI Routing Summary</span>
        </div>
        <LanguageBadge lang={grievance.detected_language} codeMixed={grievance.is_code_mixed} />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
        <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
          <div className="text-xs text-[#5579A6] font-medium mb-1">Predicted Department</div>
          <div className="font-semibold text-[#101B2D]">
            {grievance.assigned_department_name || "Pending Assignment"}
          </div>
          <div className="text-xs text-[#243449] mt-0.5">{grievance.predicted_subcategory}</div>
        </div>

        <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
          <div className="text-xs text-[#5579A6] font-medium mb-1">Classification Confidence</div>
          <div className="flex items-center gap-2">
            <span className="text-lg font-bold text-[#101B2D]">{confidencePct}%</span>
            {grievance.manual_verification_required && (
              <span className="text-[11px] px-2 py-0.5 rounded bg-amber-100 text-amber-800 font-semibold">
                Manual Verification
              </span>
            )}
          </div>
          <div className="w-full h-1.5 bg-[#E7EBF0] rounded-full mt-1.5 overflow-hidden">
            <div
              className="h-full bg-[#21A6A0] rounded-full"
              style={{ width: `${Math.min(100, confidencePct)}%` }}
            />
          </div>
        </div>

        <div className="p-3 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]">
          <div className="text-xs text-[#5579A6] font-medium mb-1">Urgency Assessment</div>
          <div className="flex items-center gap-2">
            <PriorityBadge priority={grievance.priority} />
            <span className="text-xs font-semibold text-[#243449]">
              Score: {grievance.urgency_score}/100
            </span>
          </div>
          <div className="text-xs text-[#243449] mt-1">{grievance.urgency_reason}</div>
        </div>
      </div>

      <div className="text-sm space-y-2">
        <div className="flex items-center gap-1.5 font-medium text-[#243449]">
          <Sparkles className="w-4 h-4 text-[#21A6A0]" />
          <span>Influential Phrases &amp; Routing Reasoning</span>
        </div>
        {grievance.important_keywords.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {grievance.important_keywords.map((kw) => (
              <span
                key={kw}
                className="px-2 py-0.5 rounded bg-[#E7EBF0] text-[#101B2D] text-xs font-medium"
              >
                {kw}
              </span>
            ))}
          </div>
        )}
        <p className="text-[#243449] leading-relaxed bg-[#F7F8FA] p-3 rounded-lg border border-[#E7EBF0]">
          {grievance.routing_explanation}
        </p>
      </div>

      {grievance.similar_grievances.length > 0 && (
        <div className="pt-2 border-t border-[#E7EBF0]">
          <div className="flex items-center gap-1.5 text-sm font-semibold text-[#101B2D] mb-2">
            <CopyCheck className="w-4 h-4 text-[#5579A6]" />
            <span>
              Related / Potential Duplicate Grievances ({grievance.similar_grievances.length})
            </span>
          </div>
          <div className="space-y-2">
            {grievance.similar_grievances.map((dup) => (
              <div
                key={`${dup.matched_grievance_id}-${dup.link_id || "m"}`}
                className="flex flex-wrap items-center justify-between gap-2 text-xs p-2.5 rounded-lg bg-[#F7F8FA] border border-[#E7EBF0]"
              >
                <div>
                  <Link
                    to={`/track?id=${encodeURIComponent(dup.matched_tracking_id)}`}
                    className="font-semibold text-[#21A6A0] hover:underline"
                  >
                    {dup.matched_tracking_id}
                  </Link>{" "}
                  — <span className="text-[#101B2D]">{dup.matched_subject}</span>
                  <span className="text-[#5579A6]"> ({dup.matched_locality})</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-[#243449]">
                    {Math.round(dup.semantic_similarity * 100)}% match
                  </span>
                  {dup.location_match && (
                    <span className="px-1.5 py-0.5 rounded bg-teal-50 text-teal-700 border border-teal-200">
                      Same Locality
                    </span>
                  )}
                  <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                    {dup.likelihood}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {(grievance.priority === "CRITICAL" || grievance.priority === "HIGH") && (
        <div className="flex items-start gap-2 text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-lg p-3">
          <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
          <span>
            Automated priority scoring supports administrative triage only and is not a substitute
            for emergency services. Dial 100 / 108 / 112 immediately for life-threatening dangers.
          </span>
        </div>
      )}
    </div>
  );
}

