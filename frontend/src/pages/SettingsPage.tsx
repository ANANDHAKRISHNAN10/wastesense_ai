import { useState } from "react";

export default function SettingsPage({ wsConnected }: { wsConnected: boolean }) {
  const [highThresh, setHighThresh] = useState(75);
  const [medThresh, setMedThresh] = useState(45);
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
        <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1">
          <div className="flex justify-between"><span>Backend WebSocket:</span><strong className={wsConnected ? "text-emerald-600" : "text-red-600"}>{wsConnected ? "Connected" : "Disconnected"}</strong></div>
          <div className="flex justify-between"><span>Microcontroller Link:</span><strong className="text-slate-700">USB Serial (115200 baud)</strong></div>
        </div>
      </div>
    </div>
  );
}