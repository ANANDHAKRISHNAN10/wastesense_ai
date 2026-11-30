import { firebaseSignOutClient } from "../lib/firebase";
import type {
  AnalyticsSummary,
  AuthTokenResponse,
  BinStatus,
  ControlState,
  DetectionEvent,
  SegregationReport,
  StreamStatus,
  UserProfile,
  UserRole,
  WasteCategory,
} from "../types/waste";

export const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
export const WS_URL = import.meta.env.VITE_WS_URL || "ws://127.0.0.1:8000/ws/live";

const TOKEN_STORAGE_KEY = "wastesense_token";
const USER_STORAGE_KEY = "wastesense_user";

export class UnauthorizedError extends Error {
  constructor(message = "Session expired. Please sign in again.") {
    super(message);
    this.name = "UnauthorizedError";
  }
}

function saveSession(token: string, user: UserProfile) {
  localStorage.setItem(TOKEN_STORAGE_KEY, token);
  localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
}

function clearSession() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
  localStorage.removeItem(USER_STORAGE_KEY);
}

function authHeaders(): HeadersInit {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function parseErrorMessage(res: Response): Promise<string> {
  const errText = await res.text();
  try {
    const parsed = JSON.parse(errText);
    if (parsed?.detail) {
      if (Array.isArray(parsed.detail)) {
        return parsed.detail.map((d: { msg?: string }) => d.msg || "").filter(Boolean).join("; ") || errText;
      }
      return String(parsed.detail);
    }
  } catch {
    // Non-JSON error response
  }
  return errText || `HTTP ${res.status}`;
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
      clearSession();
      throw new UnauthorizedError(await parseErrorMessage(res));
    }
    throw new Error(await parseErrorMessage(res));
  }
  return res.json();
}

export const api = {
  getStoredUser: (): UserProfile | null => {
    const raw = localStorage.getItem(USER_STORAGE_KEY);
    if (!raw) return null;
    try {
      return JSON.parse(raw) as UserProfile;
    } catch {
      return null;
    }
  },

  hasToken: (): boolean => Boolean(localStorage.getItem(TOKEN_STORAGE_KEY)),

  signup: async (payload: {
    username: string;
    email: string;
    password: string;
    full_name: string;
  }): Promise<UserProfile> => {
    const res = await fetch(`${API_BASE}/api/auth/signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(await parseErrorMessage(res));
    }
    const data = (await res.json()) as AuthTokenResponse;
    saveSession(data.access_token, data.user);
    return data.user;
  },

  login: async (identifier: string, password: string): Promise<UserProfile> => {
    const res = await fetch(`${API_BASE}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ identifier, password }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorMessage(res));
    }
    const data = (await res.json()) as AuthTokenResponse;
    saveSession(data.access_token, data.user);
    return data.user;
  },

  loginWithFirebase: async (payload: {
    id_token: string;
    full_name?: string;
    username?: string;
  }): Promise<UserProfile> => {
    const res = await fetch(`${API_BASE}/api/auth/firebase`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(await parseErrorMessage(res));
    }
    const data = (await res.json()) as AuthTokenResponse;
    saveSession(data.access_token, data.user);
    return data.user;
  },

  getMe: async (): Promise<UserProfile> => {
    const user = await request<UserProfile>("/api/auth/me");
    const token = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (token) saveSession(token, user);
    return user;
  },

  updateMe: async (payload: {
    full_name?: string;
    current_password?: string;
    new_password?: string;
  }): Promise<UserProfile> => {
    const user = await request<UserProfile>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    const token = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (token) saveSession(token, user);
    return user;
  },

  listUsers: () => request<UserProfile[]>("/api/auth/users"),

  updateUserAdmin: (userId: number, payload: { role?: UserRole; is_active?: boolean }) =>
    request<UserProfile>(`/api/auth/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  logout: () => {
    clearSession();
    void firebaseSignOutClient();
  },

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

  clearUncertainDetections: () =>
    request<{ deleted: number }>("/api/detections/uncertain?unreviewed_only=false", {
      method: "DELETE",
    }),

  clearAllDetections: () =>
    request<{ deleted: number }>("/api/detections", {
      method: "DELETE",
    }),

  deleteDetection: (eventId: number) =>
    request<{ deleted: number }>(`/api/detections/${eventId}`, {
      method: "DELETE",
    }),

  triggerEstop: () =>
    request<ControlState>("/api/control/estop", { method: "POST" }),

  resumeSystem: () =>
    request<ControlState>("/api/control/resume", { method: "POST" }),

  manualSort: (binId: number) =>
    request<{ queued_bin_id: number }>(`/api/control/manual-sort/${binId}`, { method: "POST" }),
};
