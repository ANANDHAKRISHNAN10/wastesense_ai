import { useState } from "react";
import type { BinStatus, ControlState, DetectionEvent, StreamStatus } from "../types/waste";
import { Video, Activity, OctagonAlert, Play, SlidersHorizontal } from "lucide-react";

const STREAM_URL = import.meta.env.VITE_CAMERA_STREAM_URL || "http://127.0.0.1:8000/video_feed";

interface Props {
  latest: DetectionEvent | null;
  recent: DetectionEvent[];
  streamStatus: StreamStatus | null;
  controlState: ControlState | null;
  bins: BinStatus[];
  canOperate: boolean;
  onToggleEstop: () => Promise<void>;
  onManualSort: (binId: number) => Promise<void>;
}

export default function LiveDetectionPage({
  latest,
  recent,
  streamStatus,
  controlState,
  bins,
  canOperate,
  onToggleEstop,
  onManualSort,
}: Props) {
  const [streamError, setStreamError] = useState(false);
  const [manualBin, setManualBin] = useState<number>(3);

  const canShowStream = Boolean(streamStatus?.streaming) && !streamError;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <div className="lg:col-span-2 bg-slate-900 rounded-xl overflow-hidden border border-slate-800 flex flex-col">
        <div className="px-4 py-3 bg-slate-800 flex items-center justify-between text-white text-sm">
          <span className="flex items-center gap-2 font-medium"><Video className="w-4 h-4 text-emerald-400" /> Live AI Camera Feed (Annotated)</span>
          <span className={`text-xs px-2 py-0.5 rounded ${canShowStream ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-700 text-slate-300"}`}>
            {canShowStream ? "Bounding Boxes Active" : "Stream Standby"}
          </span>
        </div>
        <div className="relative flex-1 min-h-[360px] flex items-center justify-center bg-slate-950">
          {canShowStream ? (
            <img src={STREAM_URL} alt="Live YOLO Feed" onError={() => setStreamError(true)} className="w-full h-full object-contain" />
          ) : (
            <div className="text-center p-8 text-slate-400">
              <p className="font-medium text-slate-200">
                {streamError ? "Camera MJPEG stream interrupted" : "Camera stream waiting for detector"}
              </p>
              <p className="text-xs mt-1">
                Start <code className="text-emerald-400">python src/central_controller.py --simulate</code> to push live frames to{" "}
                <code className="text-emerald-400">{STREAM_URL}</code>
              </p>
              <button onClick={() => setStreamError(false)} className="mt-4 px-3 py-1.5 text-xs bg-emerald-600 text-white rounded-lg hover:bg-emerald-700">
                Retry Stream
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-col justify-between space-y-5">
        <div className="space-y-4">
          <h3 className="font-semibold text-slate-800 flex items-center gap-2">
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
                  <span className="text-amber-600">{latest.failure_reason || "Hold / Manual Check Required"}</span>
                )}
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-400">Waiting for next object in scanning zone...</p>
          )}

          {canOperate && (
            <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50 space-y-2.5">
              <div className="text-xs font-semibold uppercase text-slate-600 flex items-center gap-1.5">
                <SlidersHorizontal className="w-3.5 h-3.5" /> Hardware Override
              </div>
              <div className="flex gap-2">
                <select
                  value={manualBin}
                  onChange={(e) => setManualBin(Number(e.target.value))}
                  className="flex-1 text-xs border border-slate-300 rounded-md px-2 py-1.5 bg-white"
                >
                  {bins.map((b) => (
                    <option key={b.bin_id} value={b.bin_id}>
                      Bin {b.bin_id} — {b.category_name}
                    </option>
                  ))}
                </select>
                <button
                  onClick={() => void onManualSort(manualBin)}
                  disabled={Boolean(controlState?.estop)}
                  className="px-3 py-1.5 text-xs font-medium rounded-md bg-slate-800 text-white hover:bg-slate-700 disabled:opacity-50"
                >
                  Actuate
                </button>
              </div>
              <button
                onClick={() => void onToggleEstop()}
                className={`w-full py-1.5 text-xs font-medium rounded-md flex items-center justify-center gap-1.5 ${
                  controlState?.estop
                    ? "bg-emerald-600 hover:bg-emerald-700 text-white"
                    : "bg-red-600 hover:bg-red-700 text-white"
                }`}
              >
                {controlState?.estop ? (
                  <><Play className="w-3.5 h-3.5" /> Resume Conveyor</>
                ) : (
                  <><OctagonAlert className="w-3.5 h-3.5" /> Emergency Stop</>
                )}
              </button>
            </div>
          )}
        </div>

        <div>
          <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">Live Event Stream</h4>
          <div className="space-y-2 max-h-56 overflow-y-auto">
            {recent.length === 0 ? (
              <p className="text-xs text-slate-400">No live events yet.</p>
            ) : (
              recent.slice(0, 6).map((item) => (
                <div key={item.id} className="text-xs p-2.5 rounded-lg border border-slate-100 bg-slate-50 flex justify-between">
                  <span><strong>{item.object_name}</strong> ({item.category})</span>
                  <span className="text-slate-500">{(item.confidence_score * 100).toFixed(0)}%</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
