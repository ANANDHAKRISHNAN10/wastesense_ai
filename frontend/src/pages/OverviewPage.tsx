import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell } from "recharts";
import type { AnalyticsSummary, DetectionEvent, SegregationReport } from "../types/waste";
import { CheckCircle2, Layers, PackageCheck, AlertTriangle } from "lucide-react";

const COLORS = ["#10b981", "#3b82f6", "#f59e0b", "#64748b", "#06b6d4", "#8b5cf6", "#ef4444", "#ec4899", "#334155"];

interface Props {
  summary: AnalyticsSummary | null;
  dailyReport: SegregationReport | null;
  weeklyReport: SegregationReport | null;
  recent: DetectionEvent[];
}

export default function OverviewPage({ summary, dailyReport, weeklyReport, recent }: Props) {
  if (!summary) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-slate-500">No telemetry recorded yet. Start the AI detector to populate live metrics.</div>;
  }

  const categoryData = Object.entries(summary.category_wise_statistics).map(([name, value]) => ({ name, value }));
  const periodData = [
    { name: "Daily", Succeeded: dailyReport?.succeeded ?? 0, Failed: dailyReport?.failed ?? 0 },
    { name: "Weekly", Succeeded: weeklyReport?.succeeded ?? 0, Failed: weeklyReport?.failed ?? 0 },
  ];

  const successfulSorts = Math.max(0, summary.total_waste_processed - summary.sorting_failures);

  const kpis = [
    { label: "Total Waste Processed", value: summary.total_waste_processed, icon: PackageCheck, accent: "text-emerald-600" },
    { label: "Successful Sorts", value: successfulSorts, icon: Layers, accent: "text-slate-700" },
    { label: "Segregation Rate", value: `${summary.sorting_success_rate_pct}%`, icon: CheckCircle2, accent: "text-emerald-600" },
    { label: "Sorting Failures", value: summary.sorting_failures, icon: AlertTriangle, accent: "text-amber-600" },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map(({ label, value, icon: Icon, accent }) => (
          <div key={label} className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs flex items-center justify-between">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">{value}</p>
            </div>
            <Icon className={`w-8 h-8 ${accent}`} />
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white p-5 rounded-xl border border-slate-200">
          <h3 className="font-semibold text-slate-800 mb-4">Category-Wise Waste Distribution</h3>
          {categoryData.length === 0 ? (
            <p className="text-sm text-slate-400 py-12 text-center">No categorized items yet.</p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={categoryData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={85} label>
                    {categoryData.map((_, idx) => <Cell key={idx} fill={COLORS[idx % COLORS.length]} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200">
          <h3 className="font-semibold text-slate-800 mb-4">Daily vs. Weekly Segregation</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={periodData}>
                <XAxis dataKey="name" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="Succeeded" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Failed" fill="#ef4444" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="bg-white p-5 rounded-xl border border-slate-200">
        <h3 className="font-semibold text-slate-800 mb-3">Recent Activity</h3>
        {recent.length === 0 ? (
          <p className="text-sm text-slate-400">No recent detections.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-xs uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-2">Object</th>
                  <th>Category</th>
                  <th>Confidence</th>
                  <th>Bin</th>
                  <th>Status</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {recent.slice(0, 8).map((ev) => (
                  <tr key={ev.id} className="hover:bg-slate-50">
                    <td className="py-2.5 font-medium text-slate-900">{ev.object_name}</td>
                    <td>{ev.category}</td>
                    <td>{(ev.confidence_score * 100).toFixed(1)}%</td>
                    <td>Bin {ev.destination_bin_id}</td>
                    <td>
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${ev.sorting_success ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700"}`}>
                        {ev.sorting_success ? "Sorted" : "Failed"}
                      </span>
                    </td>
                    <td className="text-slate-500">{new Date(ev.timestamp).toLocaleTimeString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}