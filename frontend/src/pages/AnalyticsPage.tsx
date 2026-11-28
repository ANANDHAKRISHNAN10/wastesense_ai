import { useState } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell } from "recharts";
import type { AnalyticsSummary, SegregationReport } from "../types/waste";

const RECYCLABLE = new Set(["Paper", "Plastic", "Metal", "Glass", "E-waste"]);

interface Props {
  summary: AnalyticsSummary | null;
  dailyReport: SegregationReport | null;
  weeklyReport: SegregationReport | null;
}

export default function AnalyticsPage({ summary, dailyReport, weeklyReport }: Props) {
  const [range, setRange] = useState<"daily" | "weekly">("weekly");
  const activeReport = range === "daily" ? dailyReport : weeklyReport;

  const breakdown = Object.entries(activeReport?.category_breakdown || {}).map(([category, count]) => ({
    category,
    count,
  }));

  let recyclable = 0;
  let nonRecyclable = 0;
  Object.entries(summary?.category_wise_statistics || {}).forEach(([cat, count]) => {
    if (RECYCLABLE.has(cat)) recyclable += count;
    else nonRecyclable += count;
  });

  const recycleData = [
    { name: "Recyclable", value: recyclable },
    { name: "Non-Recyclable / Organic", value: nonRecyclable },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-slate-800">Waste Analytics & Reports</h2>
        <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1">
          {(["daily", "weekly"] as const).map((p) => (
            <button
              key={p}
              onClick={() => setRange(p)}
              className={`px-3 py-1 text-xs font-medium rounded-md capitalize ${range === p ? "bg-emerald-600 text-white" : "text-slate-600 hover:bg-slate-100"}`}
            >
              {p} Report
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white p-5 rounded-xl border border-slate-200">
          <h3 className="font-semibold text-slate-800 mb-4 capitalize">{range} Category Distribution</h3>
          {breakdown.length === 0 ? (
            <p className="text-sm text-slate-400 py-16 text-center">No data available for this period.</p>
          ) : (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={breakdown}>
                  <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#059669" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200">
          <h3 className="font-semibold text-slate-800 mb-4">Recyclable vs. Non-Recyclable</h3>
          {recyclable + nonRecyclable === 0 ? (
            <p className="text-sm text-slate-400 py-16 text-center">No waste composition recorded yet.</p>
          ) : (
            <>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={recycleData} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={50} outerRadius={80} label>
                      <Cell fill="#10b981" />
                      <Cell fill="#475569" />
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="flex justify-around text-xs text-slate-600 pt-2 border-t border-slate-100">
                <span>Recyclable: <strong className="text-emerald-600">{recyclable}</strong></span>
                <span>Non-Recyclable: <strong>{nonRecyclable}</strong></span>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}