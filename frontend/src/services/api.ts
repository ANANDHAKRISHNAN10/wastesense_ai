import type {
  AnalyticsSummary,
  BinStatus,
  ControlState,
  DetectionEvent,
  SegregationReport,
  StreamStatus,
  WasteCategory,
} from "../types/waste";

export const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
export const WS_URL = import.meta.env.VITE_WS_URL || "ws://127.0.0.1:8000/ws/live";

export class UnauthorizedError extends Error {
  constructor(message = "Session expired. Please sign in as Admin again.") {
    super(message);
    this.name = "UnauthorizedError";
  }
}

function authHeaders(): HeadersInit {
  const token = localStorage.getItem("wastesense_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    if (res.status === 401) {
      localStorage.removeItem("wastesense_token");
      throw new UnauthorizedError();
    }
    const errText = await res.text();
    try {
      const parsed = JSON.parse(errText);
      if (parsed?.detail) {
        throw new Error(String(parsed.detail));
      }
    } catch (e) {
      if (e instanceof Error && e.message !== errText && !errText.trim().startsWith("{")) {
        throw e;
      }
    }
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  login: async (username: string, password: string): Promise<string> => {
    const body = new URLSearchParams({ username, password });
    const res = await fetch(`${API_BASE}/api/auth/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
    });
    if (!res.ok) throw new Error("Invalid admin credentials");
    const data = await res.json();
    localStorage.setItem("wastesense_token", data.access_token);
    return data.access_token;
  },

  logout: () => localStorage.removeItem("wastesense_token"),
  isAuthenticated: () => Boolean(localStorage.getItem("wastesense_token")),

  getSummary: () => request<AnalyticsSummary>("/api/analytics/summary"),
  getReport: (period: "daily" | "weekly") =>
    request<SegregationReport>(`/api/analytics/reports?period=${period}`),
  getRecentDetections: (limit = 30) =>
    request<DetectionEvent[]>(`/api/detections/recent?limit=${limit}`),
  getUncertainDetections: () =>
    request<DetectionEvent[]>("/api/detections/uncertain?unreviewed_only=true"),
  getBins: () => request<BinStatus[]>("/api/bins"),
  getControlState: () => request<ControlState>("/api/control/state"),
  getStreamStatus: () => request<StreamStatus>("/api/stream/status"),

  emptyBin: (binId: number) =>
    request<BinStatus>(`/api/bins/${binId}/empty`, { method: "POST" }),

  reviewDetection: (eventId: number, corrected_category: WasteCategory) =>
    request<DetectionEvent>(`/api/detections/${eventId}/review`, {
      method: "PATCH",
      body: JSON.stringify({ corrected_category }),
    }),

  triggerEstop: () =>
    request<ControlState>("/api/control/estop", { method: "POST" }),

  resumeSystem: () =>
    request<ControlState>("/api/control/resume", { method: "POST" }),

  manualSort: (binId: number) =>
    request<{ queued_bin_id: number }>(`/api/control/manual-sort/${binId}`, { method: "POST" }),
};
