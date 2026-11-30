import { useState } from "react";
import { Trash2 } from "lucide-react";
import type { AnalyticsSummary, DetectionEvent, WasteCategory } from "../types/waste";
import { API_BASE } from "../services/api";

const CATEGORIES: WasteCategory[] = [
  "Biodegradable", "Paper", "Plastic", "Metal", "Glass", "E-waste", "Hazardous", "Sanitary", "Other/Unknown",
];

interface Props {
  summary: AnalyticsSummary | null;
  uncertain: DetectionEvent[];
  canOperate: boolean;
  isAdmin: boolean;
  isSignedIn: boolean;
  onReview: (id: number, cat: WasteCategory) => Promise<void>;
  onDeleteDetection: (id: number) => Promise<void>;
  onClearUncertain: () => Promise<void>;
  onClearAllHistory: () => Promise<void>;
}

export default function ModelInfoPage({
  summary,
  uncertain,
  canOperate,
  isAdmin,
  isSignedIn,
  onReview,
  onDeleteDetection,
  onClearUncertain,
  onClearAllHistory,
}: Props) {
  const conf = summary?.confidence_statistics;
  const [hiddenImages, setHiddenImages] = useState<Record<number, boolean>>({});

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <p className="text-xs text-slate-500 uppercase">Active Model</p>
          <p className="text-lg font-bold text-slate-900 mt-1">YOLO26s (9 Unified Classes)</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <p className="text-xs text-slate-500 uppercase">Avg Confidence</p>
          <p className="text-lg font-bold text-emerald-600 mt-1">{conf ? `${(conf.average * 100).toFixed(1)}%` : "—"}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <p className="text-xs text-slate-500 uppercase">Min / Max Conf</p>
          <p className="text-lg font-bold text-slate-800 mt-1">
            {conf ? `${(conf.min * 100).toFixed(0)}% / ${(conf.max * 100).toFixed(0)}%` : "—"}
          </p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <p className="text-xs text-slate-500 uppercase">Pending Review</p>
          <p className="text-lg font-bold text-amber-600 mt-1">{uncertain.length}</p>
        </div>
      </div>

      <div className="bg-white p-5 rounded-xl border border-slate-200">
        <div className="flex items-center justify-between gap-3 mb-3 flex-wrap">
          <h3 className="font-semibold text-slate-800">Uncertain / Unknown Detections (Active Learning Queue)</h3>
          <div className="flex items-center gap-2 flex-wrap">
            {canOperate && uncertain.length > 0 && (
              <button
                type="button"
                onClick={() => void onClearUncertain()}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 font-medium"
              >
                <Trash2 className="w-3.5 h-3.5" /> Clear All Images ({uncertain.length})
              </button>
            )}
            {isAdmin && (summary?.total_waste_processed ?? 0) > 0 && (
              <button
                type="button"
                onClick={() => {
                  if (window.confirm("Delete ALL historical detection events and reset analytics counts?")) {
                    void onClearAllHistory();
                  }
                }}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-medium"
              >
                <Trash2 className="w-3.5 h-3.5" /> Reset All History
              </button>
            )}
          </div>
        </div>
        {uncertain.length === 0 ? (
          <p className="text-sm text-slate-400">No unreviewed uncertain detections.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {uncertain.map((ev) => (
              <div key={ev.id} className="border border-slate-200 rounded-lg p-3 space-y-2">
                {ev.image_path && !hiddenImages[ev.id] && (
                  <img
                    src={`${API_BASE}${ev.image_path}`}
                    alt={ev.object_name}
                    onError={() => setHiddenImages((prev) => ({ ...prev, [ev.id]: true }))}
                    className="w-full h-36 object-cover rounded bg-slate-100"
                  />
                )}
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium">{ev.object_name} ({(ev.confidence_score * 100).toFixed(1)}%)</div>
                    <div className="text-xs text-slate-500">Predicted: {ev.category}</div>
                  </div>
                  {canOperate && (
                    <button
                      type="button"
                      onClick={() => void onDeleteDetection(ev.id)}
                      className="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded"
                      title="Remove item"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
                {canOperate ? (
                  <select
                    defaultValue=""
                    onChange={(e) => e.target.value && onReview(ev.id, e.target.value as WasteCategory)}
                    className="w-full text-xs border border-slate-300 rounded p-1.5 bg-white"
                  >
                    <option value="" disabled>Assign correct label...</option>
                    {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                ) : (
                  <p className="text-xs text-amber-600">
                    {isSignedIn
                      ? "Viewer role is read-only. Ask an Admin for Operator access."
                      : "Sign in as Operator or Admin to relabel."}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}