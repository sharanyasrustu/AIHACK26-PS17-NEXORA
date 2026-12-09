import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowRight,
  BrainCircuit,
  Clock,
  CopyCheck,
  FileSearch,
  Globe2,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { api } from "../services/api";
import type { OverviewAnalytics } from "../types";

export function LandingPage() {
  const [stats, setStats] = useState<OverviewAnalytics | null>(null);

  useEffect(() => {
    api.getOverview().then(setStats).catch(() => {});
  }, []);

  return (
    <div className="space-y-16 pb-8">
      {/* Hero */}
      <section className="bg-[#101B2D] text-white border-b border-[#243449]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 lg:py-20 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
            className="lg:col-span-7 space-y-6"
          >
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#243449] text-[#21A6A0] text-xs font-semibold tracking-wide">
              <Sparkles className="w-3.5 h-3.5" />
              SMART INDIA HACKATHON • PS-17 CIVIC INTELLIGENCE
            </div>
            <h1 className="text-4xl sm:text-5xl font-bold tracking-tight leading-tight">
              Your Voice Deserves Action.
            </h1>
            <p className="text-lg text-[#CBD5E1] max-w-2xl leading-relaxed">
              An intelligent grievance management platform that understands your concerns, connects
              them to the right authorities and keeps you informed at every step.
            </p>
            <div className="flex flex-wrap gap-3 pt-2">
              <Link
                to="/submit"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-lg bg-[#21A6A0] hover:bg-[#1B8E89] text-white font-semibold text-sm transition-colors"
              >
                Submit a Grievance
                <ArrowRight className="w-4 h-4" />
              </Link>
              <Link
                to="/track"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-lg bg-[#243449] hover:bg-[#2F435E] text-white font-semibold text-sm border border-[#3B516E] transition-colors"
              >
                <FileSearch className="w-4 h-4 text-[#21A6A0]" />
                Track Complaint
              </Link>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.1 }}
            className="lg:col-span-5 bg-[#243449] rounded-xl p-6 border border-[#364B66] space-y-4"
          >
            <div className="text-xs font-semibold uppercase tracking-wider text-[#21A6A0]">
              Live Public Service Metrics
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div className="bg-[#101B2D] p-4 rounded-lg border border-[#324660]">
                <div className="text-2xl font-bold">{stats ? stats.total_grievances : "—"}</div>
                <div className="text-xs text-[#A9BCD3] mt-1">Total Grievances Logged</div>
              </div>
              <div className="bg-[#101B2D] p-4 rounded-lg border border-[#324660]">
                <div className="text-2xl font-bold text-[#21A6A0]">
                  {stats ? `${stats.sla_compliance_rate}%` : "—"}
                </div>
                <div className="text-xs text-[#A9BCD3] mt-1">SLA Compliance Rate</div>
              </div>
              <div className="bg-[#101B2D] p-4 rounded-lg border border-[#324660]">
                <div className="text-2xl font-bold">{stats ? stats.resolved : "—"}</div>
                <div className="text-xs text-[#A9BCD3] mt-1">Complaints Resolved</div>
              </div>
              <div className="bg-[#101B2D] p-4 rounded-lg border border-[#324660]">
                <div className="text-2xl font-bold">{stats ? stats.auto_routed_count : "—"}</div>
                <div className="text-xs text-[#A9BCD3] mt-1">AI Auto-Routed Cases</div>
              </div>
            </div>
            <p className="text-[11px] text-[#94A3B8]">
              Calculated live from database records. Citizen PII is never published.
            </p>
          </motion.div>
        </div>
      </section>

      {/* Supported Languages */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-6">
        <div className="max-w-2xl">
          <h2 className="text-2xl font-bold text-[#101B2D]">
            Speak or Type Naturally — In Your Own Language
          </h2>
          <p className="text-sm text-[#5579A6] mt-1">
            VYORA AI preserves your original complaint text and understands English, Telugu script,
            and Telugu-English code-mixed expressions seamlessly.
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {[
            {
              tag: "English",
              sample: '"There is no drinking water supply in our street for three days."',
              dept: "Water Supply and Sanitation",
            },
            {
              tag: "Telugu (తెలుగు)",
              sample: '"మా వీధిలో మూడు రోజులుగా తాగునీరు రావడం లేదు."',
              dept: "Water Supply and Sanitation",
            },
            {
              tag: "Telugu-English Code-Mixed",
              sample: '"Street lights work avvatledu, night time lo chala problem avutundi."',
              dept: "Electricity Department",
            },
          ].map((ex) => (
            <div
              key={ex.tag}
              className="bg-white rounded-xl border border-[#E7EBF0] p-5 shadow-sm space-y-3"
            >
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#21A6A0]">
                <Globe2 className="w-4 h-4" />
                <span>{ex.tag}</span>
              </div>
              <p className="text-sm font-medium text-[#101B2D] leading-relaxed">{ex.sample}</p>
              <div className="text-xs text-[#5579A6] pt-2 border-t border-[#E7EBF0]">
                Routed to: <span className="font-semibold text-[#243449]">{ex.dept}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* How AI Works */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-6">
        <div className="max-w-2xl">
          <h2 className="text-2xl font-bold text-[#101B2D]">How VYORA AI Processes Grievances</h2>
          <p className="text-sm text-[#5579A6] mt-1">
            Transparent, CPU-efficient NLP pipeline connecting citizens directly with department
            officers and SLA tracking.
          </p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {[
            {
              icon: BrainCircuit,
              title: "1. Multilingual Understanding",
              desc: "Detects English, Telugu, and Tanglish code-mixing while retaining the original submission verbatim.",
            },
            {
              icon: ShieldAlert,
              title: "2. Urgency & Safety Triage",
              desc: "Combines explicit hazard rules with context scoring to prioritize CRITICAL and HIGH risks.",
            },
            {
              icon: CopyCheck,
              title: "3. Semantic Duplicate Linking",
              desc: "Uses vector similarity and locality matching to cluster related reports without discarding citizen voices.",
            },
            {
              icon: Clock,
              title: "4. Smart Routing & SLA",
              desc: "Assigns department officers, issues bilingual acknowledgements, and monitors configurable SLA deadlines.",
            },
          ].map((step) => (
            <div
              key={step.title}
              className="bg-white rounded-xl border border-[#E7EBF0] p-5 shadow-sm space-y-2.5"
            >
              <step.icon className="w-6 h-6 text-[#21A6A0]" />
              <h3 className="font-semibold text-[#101B2D] text-base">{step.title}</h3>
              <p className="text-sm text-[#5579A6] leading-relaxed">{step.desc}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

