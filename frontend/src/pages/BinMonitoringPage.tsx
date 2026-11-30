import type { BinStatus } from "../types/waste";
import { Trash2, AlertCircle, RotateCcw } from "lucide-react";

interface Props {
  bins: BinStatus[];
  canOperate: boolean;
  onEmptyBin: (binId: number) => Promise<void>;
}

export default function BinMonitoringPage({ bins, canOperate, onEmptyBin }: Props) {
  if (bins.length === 0) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-slate-500">No bin telemetry loaded.</div>;
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
      {bins.map((bin) => (
        <div key={bin.bin_id} className={`bg-white p-5 rounded-xl border ${bin.is_full ? "border-red-400 ring-1 ring-red-200" : "border-slate-200"}`}>
          <div className="flex items-center justify-between mb-3">
            <div>
              <span className="text-xs font-semibold text-slate-400">BIN #{bin.bin_id}</span>
              <h3 className="font-semibold text-slate-900">{bin.category_name}</h3>
            </div>
            {bin.is_full ? <AlertCircle className="w-6 h-6 text-red-500" /> : <Trash2 className="w-6 h-6 text-emerald-600" />}
          </div>

          <div className="w-full bg-slate-100 rounded-full h-3 overflow-hidden mb-2">
            <div
              className={`h-full transition-all ${bin.fill_level_pct >= 85 ? "bg-red-500" : bin.fill_level_pct >= 60 ? "bg-amber-500" : "bg-emerald-500"}`}
              style={{ width: `${Math.min(100, bin.fill_level_pct)}%` }}
            />
          </div>

          <div className="flex justify-between text-xs text-slate-600 mb-4">
            <span>Fill: <strong>{bin.fill_level_pct.toFixed(1)}%</strong></span>
            <span>Items: <strong>{bin.item_count}</strong></span>
            <span className={bin.is_full ? "text-red-600 font-semibold" : "text-emerald-600 font-medium"}>
              {bin.is_full ? "COLLECTION NEEDED" : "OK"}
            </span>
          </div>

          {canOperate && (
            <button
              onClick={() => onEmptyBin(bin.bin_id)}
              className="w-full py-1.5 text-xs font-medium rounded-lg border border-slate-200 hover:bg-slate-50 flex items-center justify-center gap-1.5 text-slate-700"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Mark Bin Emptied
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
