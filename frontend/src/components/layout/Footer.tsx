import React from "react";
import { Link } from "react-router-dom";

export function Footer() {
  return (
    <footer className="bg-[#101B2D] text-[#CBD5E1] border-t border-[#243449] mt-16">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 grid grid-cols-1 md:grid-cols-3 gap-8 text-sm">
        <div>
          <div className="text-white font-bold text-base mb-2">VYORA AI</div>
          <p className="text-[#94A3B8] leading-relaxed">
            Every Grievance Understood. Every Concern Routed. Every Citizen Heard.
            Designed for Smart India Hackathon (PS-17) Civic Governance.
          </p>
        </div>
        <div>
          <div className="text-white font-semibold mb-2">Citizen Services</div>
          <ul className="space-y-1.5 text-[#94A3B8]">
            <li>
              <Link to="/submit" className="hover:text-white">
                Register a Grievance
              </Link>
            </li>
            <li>
              <Link to="/track" className="hover:text-white">
                Track Complaint Status
              </Link>
            </li>
            <li>
              <Link to="/login" className="hover:text-white">
                Officer &amp; Administrator Login
              </Link>
            </li>
          </ul>
        </div>
        <div>
          <div className="text-white font-semibold mb-2">Transparency &amp; Safety</div>
          <p className="text-[#94A3B8] leading-relaxed">
            Personal citizen details are protected and omitted from public dashboards.
            For life-threatening emergencies, dial 100, 108, or 112 immediately.
          </p>
        </div>
      </div>
    </footer>
  );
}

