import React from "react";
import { IntelligenceHub } from "../components/chat/IntelligenceHub";

export function HubPage() {
  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-[#101B2D]">VYORA Intelligence Hub</h1>
        <p className="text-sm text-[#5579A6]">
          One Platform. Every Role. Intelligent Conversations — Multilingual Text &amp; Voice Governance.
        </p>
      </div>
      <IntelligenceHub embedded />
    </div>
  );
}

