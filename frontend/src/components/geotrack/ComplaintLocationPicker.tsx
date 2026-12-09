import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { Crosshair, Loader2, MapPin, Navigation, ShieldCheck, Trash2 } from "lucide-react";
import { useAuth } from "../../context/AuthContext";

export interface ComplaintLocationValue {
  latitude: number | null;
  longitude: number | null;
  gpsAccuracy: number | null;
  locationSource: "GPS" | "MAP" | "MANUAL" | null;
  locationAddress: string;
  locality: string;
  landmark: string;
  ward: string;
}

interface Props {
  value: ComplaintLocationValue;
  onChange: (next: ComplaintLocationValue) => void;
}

function createPinIcon(): L.DivIcon {
  return L.divIcon({
    className: "vyora-custom-pin",
    html: `<div style="width:28px;height:28px;border-radius:50% 50% 50% 0;background:#21A6A0;transform:rotate(-45deg);border:3px solid #101B2D;box-shadow:0 2px 6px rgba(0,0,0,0.35);display:flex;align-items:center;justify-content:center;"><div style="width:8px;height:8px;border-radius:50%;background:white;transform:rotate(45deg);"></div></div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 28],
  });
}

export function ComplaintLocationPicker({ value, onChange }: Props) {
  const { user, login } = useAuth();
  const [mode, setMode] = useState<"gps" | "map" | "manual">("map");
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);
  const [geoInfo, setGeoInfo] = useState<string | null>(null);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.Marker | null>(null);
  const accuracyCircleRef = useRef<L.Circle | null>(null);
  const latestValueRef = useRef(value);
  latestValueRef.current = value;

  useEffect(() => {
    if (mode === "manual" || !mapContainerRef.current || mapRef.current) return;

    const initialLat = value.latitude ?? 17.385;
    const initialLon = value.longitude ?? 78.4867;
    const map = L.map(mapContainerRef.current).setView(
      [initialLat, initialLon],
      value.latitude !== null ? 15 : 11
    );

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    map.on("click", (e: L.LeafletMouseEvent) => {
      if (!user) {
        setGeoError("Please sign in below before placing GPS or map coordinates on a complaint.");
        return;
      }
      setGeoError(null);
      const lat = Number(e.latlng.lat.toFixed(6));
      const lon = Number(e.latlng.lng.toFixed(6));
      onChange({
        ...latestValueRef.current,
        latitude: lat,
        longitude: lon,
        gpsAccuracy: null,
        locationSource: "MAP",
      });
      setGeoInfo("Map pin placed. Drag the marker if you need finer adjustment.");
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
      accuracyCircleRef.current = null;
    };
  }, [mode, user]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (value.latitude !== null && value.longitude !== null) {
      const latLng: [number, number] = [value.latitude, value.longitude];
      if (!markerRef.current) {
        const marker = L.marker(latLng, { draggable: true, icon: createPinIcon() }).addTo(map);
        marker.on("dragend", () => {
          const pos = marker.getLatLng();
          onChange({
            ...latestValueRef.current,
            latitude: Number(pos.lat.toFixed(6)),
            longitude: Number(pos.lng.toFixed(6)),
            locationSource: latestValueRef.current.locationSource === "GPS" ? "GPS" : "MAP",
          });
          setGeoInfo("Marker adjusted manually.");
        });
        markerRef.current = marker;
      } else {
        markerRef.current.setLatLng(latLng);
      }

      if (accuracyCircleRef.current) {
        accuracyCircleRef.current.remove();
        accuracyCircleRef.current = null;
      }
      if (value.gpsAccuracy && value.gpsAccuracy > 0) {
        accuracyCircleRef.current = L.circle(latLng, {
          radius: Math.min(value.gpsAccuracy, 1500),
          color: "#21A6A0",
          fillColor: "#21A6A0",
          fillOpacity: 0.15,
          weight: 1.5,
        }).addTo(map);
      }
      map.setView(latLng, Math.max(map.getZoom(), 15));
    } else {
      if (markerRef.current) {
        markerRef.current.remove();
        markerRef.current = null;
      }
      if (accuracyCircleRef.current) {
        accuracyCircleRef.current.remove();
        accuracyCircleRef.current = null;
      }
    }
  }, [value.latitude, value.longitude, value.gpsAccuracy, mode]);

  const handleUseCurrentLocation = () => {
    setMode("gps");
    setGeoError(null);
    setGeoInfo(null);

    if (!user) {
      setGeoError("Sign in as a citizen to attach GPS coordinates to your complaint.");
      return;
    }
    if (!navigator.geolocation) {
      setGeoError("Geolocation is unavailable in this browser. Use Map Select or Manual Address.");
      return;
    }

    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        const lat = Number(pos.coords.latitude.toFixed(6));
        const lon = Number(pos.coords.longitude.toFixed(6));
        const acc = Math.round(pos.coords.accuracy);
        onChange({
          ...latestValueRef.current,
          latitude: lat,
          longitude: lon,
          gpsAccuracy: acc,
          locationSource: "GPS",
        });
        setGeoInfo(`GPS locked (±${acc}m). Drag the marker to refine if inaccurate.`);
      },
      (err) => {
        setLocating(false);
        if (err.code === err.PERMISSION_DENIED) {
          setGeoError(
            "Location permission denied. You can select a spot on the map or enter your address manually."
          );
        } else if (err.code === err.POSITION_UNAVAILABLE) {
          setGeoError("Device GPS location is currently unavailable. Please use Map or Manual entry.");
        } else {
          setGeoError("Location request timed out. Please try again or place a pin on the map.");
        }
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const clearCoordinates = () => {
    onChange({
      ...value,
      latitude: null,
      longitude: null,
      gpsAccuracy: null,
      locationSource:
        value.locationAddress || value.landmark || value.ward ? "MANUAL" : null,
    });
    setGeoInfo(null);
  };

  const quickCitizenSignIn = async () => {
    try {
      await login("citizen@vyora.in", "Citizen@123");
      setGeoError(null);
    } catch {
      setGeoError("Could not sign in demo citizen automatically. Use Portal Sign In.");
    }
  };

  return (
    <div className="rounded-xl border border-[#E7EBF0] bg-[#F7F8FA] p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-2 text-sm font-bold text-[#101B2D]">
            <MapPin className="w-4 h-4 text-[#21A6A0]" />
            <span>Complaint Location (VYORA GeoTrack — Optional)</span>
          </div>
          <p className="text-xs text-[#5579A6]">
            Locate Every Grievance. Enable Faster Resolution. Coordinates are optional.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 text-xs">
          <button
            type="button"
            onClick={handleUseCurrentLocation}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-semibold border transition-colors ${
              mode === "gps"
                ? "bg-[#21A6A0] text-white border-[#21A6A0]"
                : "bg-white text-[#101B2D] border-[#E7EBF0] hover:border-[#21A6A0]"
            }`}
          >
            {locating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Crosshair className="w-3.5 h-3.5" />}
            Use My Current Location
          </button>
          <button
            type="button"
            onClick={() => setMode("map")}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-semibold border transition-colors ${
              mode === "map"
                ? "bg-[#101B2D] text-white border-[#101B2D]"
                : "bg-white text-[#101B2D] border-[#E7EBF0]"
            }`}
          >
            <Navigation className="w-3.5 h-3.5" />
            Select on Map
          </button>
          <button
            type="button"
            onClick={() => setMode("manual")}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-semibold border transition-colors ${
              mode === "manual"
                ? "bg-[#101B2D] text-white border-[#101B2D]"
                : "bg-white text-[#101B2D] border-[#E7EBF0]"
            }`}
          >
            Enter Manually
          </button>
        </div>
      </div>

      {!user && (
        <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg bg-white border border-[#E7EBF0] text-xs">
          <div className="flex items-center gap-2 text-[#243449]">
            <ShieldCheck className="w-4 h-4 text-[#21A6A0] shrink-0" />
            <span>
              To protect privacy, only authenticated citizens can attach GPS or map coordinates.
              Manual locality/address works without signing in.
            </span>
          </div>
          <button
            type="button"
            onClick={quickCitizenSignIn}
            className="px-3 py-1 rounded bg-[#101B2D] text-white font-semibold hover:bg-[#243449]"
          >
            Sign in as Demo Citizen
          </button>
        </div>
      )}

      {geoError && (
        <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
          {geoError}
        </div>
      )}
      {geoInfo && (
        <div className="p-2.5 rounded-lg bg-teal-50 border border-teal-200 text-xs text-teal-900">
          {geoInfo}
        </div>
      )}

      {mode !== "manual" && (
        <div className="space-y-2">
          <div
            ref={mapContainerRef}
            className="w-full h-64 rounded-xl border border-[#E7EBF0] overflow-hidden bg-white"
          />
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#243449]">
            {value.latitude !== null && value.longitude !== null ? (
              <div className="flex flex-wrap items-center gap-3">
                <span>
                  <strong>Coordinates:</strong> {value.latitude}, {value.longitude}
                </span>
                {value.gpsAccuracy !== null && (
                  <span className="px-2 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-200">
                    Accuracy: ±{value.gpsAccuracy}m
                  </span>
                )}
                <span className="px-2 py-0.5 rounded bg-[#E7EBF0] text-[#101B2D] font-semibold">
                  Source: {value.locationSource}
                </span>
              </div>
            ) : (
              <span className="text-[#5579A6]">
                Click anywhere on the map to drop a pin, or use "Use My Current Location".
              </span>
            )}
            {value.latitude !== null && (
              <button
                type="button"
                onClick={clearCoordinates}
                className="inline-flex items-center gap-1 text-red-600 hover:underline font-medium"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Clear Pin
              </button>
            )}
          </div>
        </div>
      )}

      {/* Manual Address / Landmark / Ward fields (always available alongside or without GPS) */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
        <div>
          <label className="block text-xs font-semibold text-[#243449] mb-1">
            Street Address (Optional)
          </label>
          <input
            type="text"
            value={value.locationAddress}
            onChange={(e) =>
              onChange({
                ...value,
                locationAddress: e.target.value,
                locationSource: value.latitude !== null ? value.locationSource : "MANUAL",
              })
            }
            placeholder="House / Street / Road details"
            className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] bg-white text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-[#243449] mb-1">
            Area / Locality *
          </label>
          <input
            type="text"
            required
            value={value.locality}
            onChange={(e) => onChange({ ...value, locality: e.target.value })}
            placeholder="e.g., Madhapur Phase 2"
            className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] bg-white text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-[#243449] mb-1">
            Landmark (Optional)
          </label>
          <input
            type="text"
            value={value.landmark}
            onChange={(e) =>
              onChange({
                ...value,
                landmark: e.target.value,
                locationSource: value.latitude !== null ? value.locationSource : "MANUAL",
              })
            }
            placeholder="e.g., Near Government High School"
            className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] bg-white text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-[#243449] mb-1">
            Ward Number / Name (Optional)
          </label>
          <input
            type="text"
            value={value.ward}
            onChange={(e) =>
              onChange({
                ...value,
                ward: e.target.value,
                locationSource: value.latitude !== null ? value.locationSource : "MANUAL",
              })
            }
            placeholder="e.g., Ward 7"
            className="w-full px-3 py-2 rounded-lg border border-[#E7EBF0] bg-white text-sm"
          />
        </div>
      </div>
    </div>
  );
}

