export type WasteCategory =
  | "Biodegradable"
  | "Paper"
  | "Plastic"
  | "Metal"
  | "Glass"
  | "E-waste"
  | "Hazardous"
  | "Sanitary"
  | "Other/Unknown";

export interface DetectionEvent {
  id: number;
  object_name: string;
  category: WasteCategory;
  confidence_score: number;
  destination_bin_id: number;
  sorting_success: boolean;
  failure_reason: string | null;
  is_uncertain: boolean;
  image_path: string | null;
  reviewed: boolean;
  corrected_category: WasteCategory | null;
  timestamp: string;
}

export interface BinStatus {
  bin_id: number;
  category_name: string;
  fill_level_pct: number;
  is_full: boolean;
  item_count: number;
  updated_at: string;
}

export interface AnalyticsSummary {
  total_waste_processed: number;
  sorting_failures: number;
  sorting_success_rate_pct: number;
  category_wise_statistics: Record<string, number>;
  confidence_statistics: {
    average: number;
    min: number;
    max: number;
  };
}

export interface SegregationReport {
  period: "daily" | "weekly";
  since_utc: string;
  total_items: number;
  succeeded: number;
  failed: number;
  category_breakdown: Record<string, number>;
}

export interface ControlState {
  estop: boolean;
  hardware_connected: boolean;
  hardware_mode: string;
  manual_sort_bin: number | null;
}

export interface StreamStatus {
  streaming: boolean;
  has_frame: boolean;
  frame_count: number;
  last_frame_at: string | null;
}

export type UserRole = "admin" | "operator" | "viewer";

export interface UserProfile {
  id: number;
  username: string;
  email: string | null;
  full_name: string;
  auth_provider: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}
