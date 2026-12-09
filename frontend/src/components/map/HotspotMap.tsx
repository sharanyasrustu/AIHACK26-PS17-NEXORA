import React, { useEffect, useRef } from "react";
import L from "leaflet";
import type { GeoTrackAdminAnalytics, HotspotPoint } from "../../types";

interface Props {
  hotspots: HotspotPoint[];
  heatmapPoints?: GeoTrackAdminAnalytics["heatmap_points"];
}

export function HotspotMap({ hotspots, heatmapPoints = [] }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current).setView([17.385, 78.4867], 7);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);

    const layer = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerRef.current = layer;

    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layer = layerRef.current;
    if (!map || !layer) return;

    layer.clearLayers();
    const bounds: [number, number][] = [];

    // Real DB-computed heatmap intensity circles
    heatmapPoints.forEach((pt) => {
      const heatColor =
        pt.priority === "CRITICAL"
          ? "#DC2626"
          : pt.priority === "HIGH"
          ? "#F59E0B"
          : "#21A6A0";
      L.circle([pt.latitude, pt.longitude], {
        radius: 550 * pt.intensity,
        color: "transparent",
        fillColor: heatColor,
        fillOpacity: 0.22 * pt.intensity,
      }).addTo(layer);
      bounds.push([pt.latitude, pt.longitude]);
    });

    hotspots.forEach((hs) => {
      const color =
        hs.top_priority === "CRITICAL"
          ? "#DC2626"
          : hs.top_priority === "HIGH"
          ? "#D97706"
          : "#21A6A0";

      const marker = L.circleMarker([hs.latitude, hs.longitude], {
        radius: Math.min(22, 8 + hs.count * 3),
        color,
        fillColor: color,
        fillOpacity: 0.48,
        weight: 2,
      });

      marker.bindPopup(
        `<div style="font-family: Inter, sans-serif; font-size: 12px; min-width: 170px;">
          <strong>${hs.locality}</strong><br/>
          <span style="color:#5579A6">${hs.mandal}, ${hs.district}</span><br/>
          <hr style="margin:4px 0; border-color:#E7EBF0"/>
          Grievances: <strong>${hs.count}</strong> (Critical: <strong>${hs.critical_count}</strong>)<br/>
          Top Dept: ${hs.top_department}<br/>
          Peak Priority: <strong>${hs.top_priority}</strong>
        </div>`
      );
      marker.addTo(layer);
      bounds.push([hs.latitude, hs.longitude]);
    });

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 12 });
    }
  }, [hotspots, heatmapPoints]);

  return (
    <div
      ref={containerRef}
      className="w-full h-[380px] rounded-xl border border-[#E7EBF0] overflow-hidden"
    />
  );
}
