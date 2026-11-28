import type {
  AnalyticsSummary,
  BinStatus,
  DetectionEvent,
  SegregationReport,
  WasteCategory,
} from "../types/waste";

export const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
export const WS_URL = import.meta.env.VITE_WS_URL || "ws://127.0.0.1:8000/ws/live";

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
    const errText = await res.text();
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

  emptyBin: (binId: number) =>
    request<BinStatus>(`/api/bins/${binId}/empty`, { method: "POST" }),

  reviewDetection: (eventId: number, corrected_category: WasteCategory) =>
    request<DetectionEvent>(`/api/detections/${eventId}/review`, {
      method: "PATCH",
      body: JSON.stringify({ corrected_category }),
    }),
};