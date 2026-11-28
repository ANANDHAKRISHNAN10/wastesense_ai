import { useState } from "react";
import type { DetectionEvent } from "../types/waste";
import { Video, Activity } from "lucide-react";

const STREAM_URL = import.meta.env.VITE_CAMERA_STREAM_URL || "http://127.0.0.1:8000/video_feed";

export default function LiveDetectionPage({ latest, recent }: { latest: DetectionEvent | null; recent: DetectionEvent[] }) {
  const [streamError, setStreamError] = useState(false);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <div className="lg:col-span-2 bg-slate-900 rounded-xl overflow-hidden border border-slate-800 flex flex-col">
        <div className="px-4 py-3 bg-slate-800 flex items-center justify-between text-white text-sm">
          <span className="flex items-center gap-2 font-medium"><Video className="w-4 h-4 text-emerald-400" /> Live AI Camera Feed (Annotated)</span>
          <span className="text-xs px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300">Bounding Boxes Active</span>
        </div>
        <div className="relative flex-1 min-h-[360px] flex items-center justify-center bg-slate-950">
          {!streamError ? (
            <img src={STREAM_URL} alt="Live YOLO Feed" onError={() => setStreamError(true)} className="w-full h-full object-contain" />
          ) : (
            <div className="text-center p-8 text-slate-400">
              <p className="font-medium text-slate-200">Camera MJPEG stream offline</p>
              <p className="text-xs mt-1">Start your Python detector stream at <code className="text-emerald-400">{STREAM_URL}</code></p>
              <button onClick={() => setStreamError(false)} className="mt-4 px-3 py-1.5 text-xs bg-emerald-600 text-white rounded-lg hover:bg-emerald-700">
                Retry Stream
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-col justify-between space-y-5">
        <div>
          <h3 className="font-semibold text-slate-800 flex items-center gap-2 mb-4">
            <Activity className="w-4 h-4 text-emerald-600" /> Current Sorting Status
          </h3>
          {latest ? (
            <div className="space-y-3 p-4 rounded-lg bg-slate-50 border border-slate-200">
              <div className="flex justify-between text-sm"><span className="text-slate-500">Object</span><span className="font-semibold">{latest.object_name}</span></div>
              <div className="flex justify-between text-sm"><span className="text-slate-500">Category</span><span className="font-semibold text-emerald-700">{latest.category}</span></div>
              <div className="flex justify-between text-sm"><span className="text-slate-500">Confidence</span><span className="font-semibold">{(latest.confidence_score * 100).toFixed(1)}%</span></div>
              <div className="flex justify-between text-sm"><span className="text-slate-500">Target Bin</span><span className="font-semibold">Bin {latest.destination_bin_id}</span></div>
              <div className="pt-2 border-t border-slate-200 text-xs font-medium">
                {latest.sorting_success ? (
                  <span className="text-emerald-600">Actuator Confirmed: Sorted</span>
                ) : (
                  <span className="text-amber-600">Hold / Manual Check Required</span>
                )}
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-400">Waiting for next object in scanning zone...</p>
          )}
        </div>

        <div>
          <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">Live Event Stream</h4>
          <div className="space-y-2 max-h-56 overflow-y-auto">
            {recent.slice(0, 6).map((item) => (
              <div key={item.id} className="text-xs p-2.5 rounded-lg border border-slate-100 bg-slate-50 flex justify-between">
                <span><strong>{item.object_name}</strong> ({item.category})</span>
                <span className="text-slate-500">{(item.confidence_score * 100).toFixed(0)}%</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}