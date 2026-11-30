import { useEffect, useState, useCallback } from "react";
import {
  LayoutDashboard,
  Video,
  BarChart3,
  Trash2,
  Cpu,
  Settings,
  Users,
  Leaf,
  LogIn,
  LogOut,
  UserPlus,
  RefreshCw,
  OctagonAlert,
  Play,
} from "lucide-react";
import { api, UnauthorizedError, WS_URL } from "./services/api";
import type {
  AnalyticsSummary,
  BinStatus,
  ControlState,
  DetectionEvent,
  SegregationReport,
  StreamStatus,
  UserProfile,
  WasteCategory,
} from "./types/waste";
import AuthModal, { type AuthMode } from "./components/AuthModal";
import OverviewPage from "./pages/OverviewPage";
import LiveDetectionPage from "./pages/LiveDetectionPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import BinMonitoringPage from "./pages/BinMonitoringPage";
import ModelInfoPage from "./pages/ModelInfoPage";
import SettingsPage from "./pages/SettingsPage";
import UsersPage from "./pages/UsersPage";

type Tab = "overview" | "live" | "analytics" | "bins" | "model" | "users" | "settings";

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
  const [controlState, setControlState] = useState<ControlState | null>(null);
  const [streamStatus, setStreamStatus] = useState<StreamStatus | null>(null);

  const [currentUser, setCurrentUser] = useState<UserProfile | null>(api.getStoredUser());
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [authModalError, setAuthModalError] = useState<string | null>(null);

  const canOperate = Boolean(
    currentUser && currentUser.is_active && (currentUser.role === "admin" || currentUser.role === "operator")
  );

  const openAuth = (mode: AuthMode, initialError: string | null = null) => {
    setAuthMode(mode);
    setAuthModalError(initialError);
    setShowAuthModal(true);
  };

  const loadAll = useCallback(async () => {
    try {
      const [s, d, w, r, u, b, c, st] = await Promise.all([
        api.getSummary(),
        api.getReport("daily"),
        api.getReport("weekly"),
        api.getRecentDetections(30),
        api.getUncertainDetections(),
        api.getBins(),
        api.getControlState(),
        api.getStreamStatus(),
      ]);
      setError(null);
      setSummary(s);
      setDailyReport(d);
      setWeeklyReport(w);
      setRecent(r);
      setUncertain(u);
      setBins(b);
      setControlState(c);
      setStreamStatus(st);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to connect to FastAPI backend.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let isMounted = true;
    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const initTimer = setTimeout(() => {
      if (!isMounted) return;
      void loadAll();
      if (api.hasToken()) {
        void api
          .getMe()
          .then((user) => {
            if (isMounted) setCurrentUser(user);
          })
          .catch(() => {
            if (isMounted) {
              api.logout();
              setCurrentUser(null);
            }
          });
      }
    }, 0);

    const connectWs = () => {
      if (!isMounted) return;
      ws = new WebSocket(WS_URL);
      ws.onopen = () => {
        if (!isMounted) {
          ws?.close();
          return;
        }
        setWsConnected(true);
      };
      ws.onclose = () => {
        if (!isMounted) return;
        setWsConnected(false);
        reconnectTimer = setTimeout(connectWs, 3000);
      };
      ws.onmessage = () => {
        if (isMounted) void loadAll();
      };
    };

    const wsTimer = setTimeout(connectWs, 100);

    return () => {
      isMounted = false;
      clearTimeout(initTimer);
      clearTimeout(wsTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [loadAll]);

  useEffect(() => {
    if (tab !== "live") return;
    const poll = setInterval(() => {
      void api.getStreamStatus().then(setStreamStatus).catch(() => {});
    }, 3000);
    return () => clearInterval(poll);
  }, [tab]);

  const handleActionError = (err: unknown) => {
    if (err instanceof UnauthorizedError) {
      setCurrentUser(null);
      openAuth("login", err.message);
      return;
    }
    setError(err instanceof Error ? err.message : "Action failed.");
  };

  const handleEmptyBin = async (binId: number) => {
    try {
      await api.emptyBin(binId);
      await loadAll();
    } catch (err) {
      handleActionError(err);
    }
  };

  const handleReview = async (id: number, cat: WasteCategory) => {
    try {
      await api.reviewDetection(id, cat);
      await loadAll();
    } catch (err) {
      handleActionError(err);
    }
  };

  const handleDeleteDetection = async (id: number) => {
    try {
      await api.deleteDetection(id);
      await loadAll();
    } catch (err) {
      handleActionError(err);
    }
  };

  const handleClearUncertain = async () => {
    try {
      await api.clearUncertainDetections();
      await loadAll();
    } catch (err) {
      handleActionError(err);
    }
  };

  const handleClearAllHistory = async () => {
    try {
      await api.clearAllDetections();
      await loadAll();
    } catch (err) {
      handleActionError(err);
    }
  };

  const handleToggleEstop = async () => {
    try {
      const updated = controlState?.estop
        ? await api.resumeSystem()
        : await api.triggerEstop();
      setControlState(updated);
    } catch (err) {
      handleActionError(err);
    }
  };

  const handleManualSort = async (binId: number) => {
    try {
      await api.manualSort(binId);
      await loadAll();
    } catch (err) {
      handleActionError(err);
    }
  };

  const navItems: { id: Tab; label: string; icon: typeof LayoutDashboard }[] = [
    { id: "overview", label: "Overview", icon: LayoutDashboard },
    { id: "live", label: "Live AI Detection", icon: Video },
    { id: "analytics", label: "Waste Analytics", icon: BarChart3 },
    { id: "bins", label: "Bin Monitoring", icon: Trash2 },
    { id: "model", label: "AI Model Info", icon: Cpu },
    { id: "users", label: currentUser?.role === "admin" ? "Account & Users" : "Account", icon: Users },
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
        <header className="bg-white border-b border-slate-200 px-6 py-3.5 flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2">
              <span className={`w-2.5 h-2.5 rounded-full ${wsConnected ? "bg-emerald-500" : "bg-red-500"}`} />
              <span className="text-xs font-medium text-slate-600">
                {wsConnected ? "Live WebSocket Connected" : "WebSocket Offline"}
              </span>
            </div>
            {controlState && (
              <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                controlState.hardware_connected
                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                  : "bg-slate-100 text-slate-500"
              }`}>
                HW: {controlState.hardware_connected ? controlState.hardware_mode : "standby"}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {canOperate && controlState && (
              <button
                onClick={handleToggleEstop}
                className={`flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg font-medium ${
                  controlState.estop
                    ? "bg-emerald-600 hover:bg-emerald-700 text-white"
                    : "bg-red-600 hover:bg-red-700 text-white"
                }`}
              >
                {controlState.estop ? <><Play className="w-3.5 h-3.5" /> Resume System</> : <><OctagonAlert className="w-3.5 h-3.5" /> E-Stop</>}
              </button>
            )}
            <button onClick={() => void loadAll()} className="p-2 text-slate-500 hover:bg-slate-100 rounded-lg" title="Refresh">
              <RefreshCw className="w-4 h-4" />
            </button>
            {currentUser ? (
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setTab("users")}
                  className="flex items-center gap-2 text-xs px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 font-medium"
                  title="Manage account"
                >
                  <span>@{currentUser.username}</span>
                  <span className="px-1.5 py-0.5 rounded bg-emerald-600/15 text-emerald-700 uppercase text-[10px] font-semibold">
                    {currentUser.role}
                  </span>
                </button>
                <button
                  onClick={() => {
                    api.logout();
                    setCurrentUser(null);
                  }}
                  className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 font-medium"
                >
                  <LogOut className="w-3.5 h-3.5" /> Sign Out
                </button>
              </div>
            ) : (
              <div className="flex items-center gap-2">
                <button
                  onClick={() => openAuth("login")}
                  className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-slate-700 font-medium"
                >
                  <LogIn className="w-3.5 h-3.5" /> Sign In
                </button>
                <button
                  onClick={() => openAuth("signup")}
                  className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-medium"
                >
                  <UserPlus className="w-3.5 h-3.5" /> Sign Up
                </button>
              </div>
            )}
          </div>
        </header>

        <nav className="md:hidden bg-slate-900 text-slate-300 px-3 py-2 flex gap-1 overflow-x-auto">
          {navItems.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-medium whitespace-nowrap ${
                tab === id ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {label}
            </button>
          ))}
        </nav>

        <main className="p-6 flex-1 overflow-y-auto">
          {controlState?.estop && (
            <div className="mb-4 p-3.5 rounded-xl bg-red-600 text-white text-sm font-medium flex items-center justify-between">
              <span>EMERGENCY STOP ACTIVE — Automated conveyor sorting is halted.</span>
              {canOperate && (
                <button onClick={handleToggleEstop} className="px-3 py-1 rounded bg-white text-red-700 text-xs font-semibold hover:bg-red-50">
                  Resume Conveyor
                </button>
              )}
            </div>
          )}
          {error && (
            <div className="mb-4 p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">
              <strong>Backend Error:</strong> {error} — Ensure FastAPI is running on <code className="font-mono">http://127.0.0.1:8000</code>.
            </div>
          )}
          {loading ? (
            <div className="text-center py-20 text-slate-400">Loading AI WasteSense telemetry...</div>
          ) : (
            <>
              {tab === "overview" && <OverviewPage summary={summary} dailyReport={dailyReport} weeklyReport={weeklyReport} recent={recent} />}
              {tab === "live" && (
                <LiveDetectionPage
                  latest={recent[0] || null}
                  recent={recent}
                  streamStatus={streamStatus}
                  controlState={controlState}
                  bins={bins}
                  canOperate={canOperate}
                  onToggleEstop={handleToggleEstop}
                  onManualSort={handleManualSort}
                />
              )}
              {tab === "analytics" && <AnalyticsPage summary={summary} dailyReport={dailyReport} weeklyReport={weeklyReport} />}
              {tab === "bins" && <BinMonitoringPage bins={bins} canOperate={canOperate} onEmptyBin={handleEmptyBin} />}
              {tab === "model" && (
                <ModelInfoPage
                  summary={summary}
                  uncertain={uncertain}
                  canOperate={canOperate}
                  isAdmin={currentUser?.role === "admin"}
                  isSignedIn={Boolean(currentUser)}
                  onReview={handleReview}
                  onDeleteDetection={handleDeleteDetection}
                  onClearUncertain={handleClearUncertain}
                  onClearAllHistory={handleClearAllHistory}
                />
              )}
              {tab === "users" && (
                <UsersPage
                  key={`${currentUser?.id ?? "anon"}-${currentUser?.role ?? "none"}`}
                  currentUser={currentUser}
                  onUserUpdated={setCurrentUser}
                  onOpenAuth={(mode) => openAuth(mode)}
                />
              )}
              {tab === "settings" && <SettingsPage wsConnected={wsConnected} controlState={controlState} streamStatus={streamStatus} />}
            </>
          )}
        </main>
      </div>

      {showAuthModal && (
        <AuthModal
          key={`${authMode}-${authModalError || ""}`}
          initialMode={authMode}
          initialError={authModalError}
          onClose={() => setShowAuthModal(false)}
          onSuccess={(user) => {
            setCurrentUser(user);
            setShowAuthModal(false);
            setAuthModalError(null);
          }}
        />
      )}
    </div>
  );
}
