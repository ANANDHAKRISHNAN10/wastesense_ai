import { useState } from "react";
import type { ControlState, StreamStatus } from "../types/waste";

interface Props {
  wsConnected: boolean;
  controlState: ControlState | null;
  streamStatus: StreamStatus | null;
}

export default function SettingsPage({ wsConnected, controlState, streamStatus }: Props) {
  const [highThresh, setHighThresh] = useState(65);
  const [medThresh, setMedThresh] = useState(42);
  const [cameraSource, setCameraSource] = useState("USB Webcam (Index 0)");

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
        <h3 className="font-semibold text-slate-800">AI Confidence Thresholds</h3>
        <div>
          <label className="text-xs font-medium text-slate-600 flex justify-between">
            <span>High Confidence (Auto-Sort)</span><span>{highThresh}%</span>
          </label>
          <input type="range" min={55} max={95} value={highThresh} onChange={(e) => setHighThresh(+e.target.value)} className="w-full accent-emerald-600" />
        </div>
        <div>
          <label className="text-xs font-medium text-slate-600 flex justify-between">
            <span>Medium Confidence (Re-inspect)</span><span>{medThresh}%</span>
          </label>
          <input type="range" min={20} max={70} value={medThresh} onChange={(e) => setMedThresh(+e.target.value)} className="w-full accent-amber-500" />
        </div>
        <p className="text-[11px] text-slate-400">
          Runtime gating defaults (65% / 42%) are configured in <code className="font-mono">config/waste_taxonomy.py</code>.
        </p>
      </div>

      <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
        <h3 className="font-semibold text-slate-800">Camera & Hardware Status</h3>
        <div>
          <label className="text-xs font-medium text-slate-600 block mb-1">Active Camera Source</label>
          <select value={cameraSource} onChange={(e) => setCameraSource(e.target.value)} className="w-full text-sm border border-slate-300 rounded-lg p-2">
            <option>USB Webcam (Index 0)</option>
            <option>Raspberry Pi Camera Module 3</option>
          </select>
        </div>
        <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1.5">
          <div className="flex justify-between">
            <span>Backend WebSocket:</span>
            <strong className={wsConnected ? "text-emerald-600" : "text-red-600"}>
              {wsConnected ? "Connected" : "Disconnected"}
            </strong>
          </div>
          <div className="flex justify-between">
            <span>Microcontroller Link:</span>
            <strong className={controlState?.hardware_connected ? "text-emerald-600" : "text-slate-600"}>
              {controlState?.hardware_connected ? `Connected (${controlState.hardware_mode})` : "Disconnected"}
            </strong>
          </div>
          <div className="flex justify-between">
            <span>Video Feed:</span>
            <strong className={streamStatus?.streaming ? "text-emerald-600" : "text-slate-600"}>
              {streamStatus?.streaming ? `Active (${streamStatus.frame_count} frames)` : "Standby"}
            </strong>
          </div>
          <div className="flex justify-between">
            <span>Emergency Stop:</span>
            <strong className={controlState?.estop ? "text-red-600" : "text-emerald-600"}>
              {controlState?.estop ? "ENGAGED" : "Clear"}
            </strong>
          </div>
        </div>
      </div>
    </div>
  );
}
