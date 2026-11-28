import { useEffect, useState, useCallback } from "react";
import { LayoutDashboard, Video, BarChart3, Trash2, Cpu, Settings, Leaf, LogIn, LogOut, RefreshCw } from "lucide-react";
import { api, WS_URL } from "./services/api";
import type { AnalyticsSummary, BinStatus, DetectionEvent, SegregationReport, WasteCategory } from "./types/waste";
import OverviewPage from "./pages/OverviewPage";
import LiveDetectionPage from "./pages/LiveDetectionPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import BinMonitoringPage from "./pages/BinMonitoringPage";
import ModelInfoPage from "./pages/ModelInfoPage";
import SettingsPage from "./pages/SettingsPage";

type Tab = "overview" | "live" | "analytics" | "bins" | "model" | "settings";

export default function App() {
  const [tab, setTab] = useState<Tab>("overview");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState(false);

  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [dailyReport, setDailyReport] = useState<SegregationReport | null>(null);
  const [weeklyReport, setWeeklyReport] = useState<SegregationReport | null>(null);
  const [recent, setRecent] = useState<DetectionEvent[]>([]);
  const [uncertain, setUncertain] = useState<DetectionEvent[]>([]);
  const [bins, setBins] = useState<BinStatus[]>([]);

  const [isAdmin, setIsAdmin] = useState(api.isAuthenticated());
  const [showLogin, setShowLogin] = useState(false);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [s, d, w, r, u, b] = await Promise.all([
        api.getSummary(),
        api.getReport("daily"),
        api.getReport("weekly"),
        api.getRecentDetections(30),
        api.getUncertainDetections(),
        api.getBins(),
      ]);
      setSummary(s);
      setDailyReport(d);
      setWeeklyReport(w);
      setRecent(r);
      setUncertain(u);
      setBins(b);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to connect to FastAPI backend.");
    } finally {
      setLoading(false);
    }
  }, []);

 useEffect(() => {
    loadAll();
    let ws: WebSocket | null = null;
    let isMounted = true;

    const timer = setTimeout(() => {
      if (!isMounted) return;
      ws = new WebSocket(WS_URL);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onmessage = () => loadAll();
    }, 100);

    return () => {
      isMounted = false;
      clearTimeout(timer);
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [loadAll]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.login(username, password);
      setIsAdmin(true);
      setShowLogin(false);
      setPassword("");
    } catch {
      alert("Invalid credentials");
    }
  };

  const handleEmptyBin = async (binId: number) => {
    await api.emptyBin(binId);
    await loadAll();
  };

  const handleReview = async (id: number, cat: WasteCategory) => {
    await api.reviewDetection(id, cat);
    await loadAll();
  };

  const navItems: { id: Tab; label: string; icon: typeof LayoutDashboard }[] = [
    { id: "overview", label: "Overview", icon: LayoutDashboard },
    { id: "live", label: "Live AI Detection", icon: Video },
    { id: "analytics", label: "Waste Analytics", icon: BarChart3 },
    { id: "bins", label: "Bin Monitoring", icon: Trash2 },
    { id: "model", label: "AI Model Info", icon: Cpu },
    { id: "settings", label: "Settings", icon: Settings },
  ];

  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="w-64 bg-slate-900 text-slate-200 hidden md:flex flex-col p-4">
        <div className="flex items-center gap-2.5 px-2 py-3 mb-6">
          <div className="p-2 rounded-lg bg-emerald-600 text-white"><Leaf className="w-5 h-5" /></div>
          <div>
            <h1 className="font-bold text-white leading-tight">AI WasteSense</h1>
            <p className="text-[11px] text-emerald-400">Intelligent Segregation</p>
          </div>
        </div>
        <nav className="space-y-1 flex-1">
          {navItems.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                tab === id ? "bg-emerald-600 text-white" : "text-slate-400 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <Icon className="w-4 h-4" /> {label}
            </button>
          ))}
        </nav>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-slate-200 px-6 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className={`w-2.5 h-2.5 rounded-full ${wsConnected ? "bg-emerald-500" : "bg-red-500"}`} />
            <span className="text-xs font-medium text-slate-600">{wsConnected ? "Live WebSocket Connected" : "Offline"}</span>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={loadAll} className="p-2 text-slate-500 hover:bg-slate-100 rounded-lg" title="Refresh">
              <RefreshCw className="w-4 h-4" />
            </button>
            {isAdmin ? (
              <button onClick={() => { api.logout(); setIsAdmin(false); }} className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium">
                <LogOut className="w-3.5 h-3.5" /> Logout Admin
              </button>
            ) : (
              <button onClick={() => setShowLogin(true)} className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-medium">
                <LogIn className="w-3.5 h-3.5" /> Admin Login
              </button>
            )}
          </div>
        </header>

        <main className="p-6 flex-1 overflow-y-auto">
          {error && (
            <div className="mb-4 p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">
              <strong>Backend Connection Error:</strong> {error} — Ensure FastAPI is running on <code className="font-mono">http://127.0.0.1:8000</code>.
            </div>
          )}
          {loading ? (
            <div className="text-center py-20 text-slate-400">Loading AI WasteSense telemetry...</div>
          ) : (
            <>
              {tab === "overview" && <OverviewPage summary={summary} dailyReport={dailyReport} weeklyReport={weeklyReport} recent={recent} />}
              {tab === "live" && <LiveDetectionPage latest={recent[0] || null} recent={recent} />}
              {tab === "analytics" && <AnalyticsPage summary={summary} dailyReport={dailyReport} weeklyReport={weeklyReport} />}
              {tab === "bins" && <BinMonitoringPage bins={bins} isAdmin={isAdmin} onEmptyBin={handleEmptyBin} />}
              {tab === "model" && <ModelInfoPage summary={summary} uncertain={uncertain} isAdmin={isAdmin} onReview={handleReview} />}
              {tab === "settings" && <SettingsPage wsConnected={wsConnected} />}
            </>
          )}
        </main>
      </div>

      {showLogin && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
          <form onSubmit={handleLogin} className="bg-white rounded-xl p-6 w-full max-w-sm space-y-4 shadow-xl">
            <h3 className="font-bold text-slate-900">Admin Authentication</h3>
            <input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Username" className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm" required />
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm" required />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowLogin(false)} className="px-3 py-1.5 text-sm text-slate-600">Cancel</button>
              <button type="submit" className="px-4 py-1.5 text-sm bg-emerald-600 text-white rounded-lg hover:bg-emerald-700">Sign In</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}