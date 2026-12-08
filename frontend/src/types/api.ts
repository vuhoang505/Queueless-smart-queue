export type Role = "super_admin" | "organization_admin" | "branch_manager" | "staff";
export type TicketStatus =
  | "waiting"
  | "calling"
  | "serving"
  | "completed"
  | "skipped"
  | "cancelled"
  | "expired"
  | "transferred";

export interface ApiErrorBody {
  code?: string;
  detail?: string | { msg: string }[];
  message?: string;
  error?: { code?: string; message?: string; details?: unknown };
}

export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export interface Organization { id: string; name: string; slug: string; active: boolean }
export interface Branch {
  email_confirmation_available?: boolean;
  id: string;
  organization_id?: string;
  name: string;
  address: string;
  timezone: string;
  phone?: string | null;
  is_open: boolean;
  today_hours?: string | null;
  active: boolean;
}
export interface Service {
  id: string;
  branch_id?: string;
  name: string;
  prefix: string;
  description?: string | null;
  estimated_service_minutes: number;
  default_priority?: number;
  waiting_count?: number;
  active: boolean;
}
export interface Counter { id: string; branch_id: string; name: string; code: string; status: "open" | "busy" | "paused" | "closed"; current_ticket?: TicketSummary | null; service_ids?: string[] }
export interface CurrentUser { id: string; email: string; full_name: string; roles: Role[]; organization_id?: string | null; branch_ids: string[] }
export interface AuthTokens { access_token: string; refresh_token: string; token_type: "bearer"; expires_in: number; user: CurrentUser }
export type TokenPair = AuthTokens;
export interface TicketSummary {
  id: string;
  display_number: string;
  status: TicketStatus;
  branch_id: string;
  branch_name?: string;
  service_id: string;
  service_name?: string;
  counter_id?: string | null;
  counter_name?: string | null;
  people_ahead: number;
  estimated_wait_minutes?: number | null;
  issued_at: string;
  called_at?: string | null;
  completed_at?: string | null;
  current_serving?: string[];
  queue_version: number;
  version: number;
}
export interface IssuedTicket extends TicketSummary { access_token: string }
export interface TicketNotification { id: string; kind: string; payload: Record<string, unknown>; created_at: string }
export type AdminTicket = Pick<TicketSummary, "id" | "display_number" | "status" | "service_name" | "counter_name" | "issued_at" | "called_at" | "completed_at">;
export interface QueueSnapshot {
  branch_id: string;
  version: number;
  generated_at: string;
  waiting_count: number;
  now_serving: TicketSummary[];
  recent_calls: TicketSummary[];
}
export interface QueueEvent {
  type: string;
  id?: string;
  version?: number;
  occurred_at?: string;
  payload?: Record<string, unknown>;
  snapshot?: { version: number };
  replayed?: boolean;
}
export interface StaffSession { id: string; branch_id: string; counter_id: string; started_at: string; ended_at?: string | null; counter: Counter }
export interface StaffPerformance { completed_count: number; skipped_count: number; average_service_minutes: number; active_minutes: number }
export interface DashboardMetrics {
  waiting_now: number;
  served_today: number;
  average_wait_minutes: number;
  open_counters: number;
  trend: { label: string; issued: number; completed: number; average_wait_minutes: number }[];
  counters: { name: string; served: number; average_service_minutes: number }[];
}
export interface AuditLog { id: string; action: string; actor_name?: string; actor_user_id?: string | null; resource_type: string; resource_id?: string; created_at: string; ip_address?: string }
export interface StaffUser { id: string; organization_id?: string | null; email: string; full_name: string; active: boolean; roles: Role[]; branch_ids: string[]; last_login_at?: string | null }
export interface QueueSettings { branch_id: string; daily_ticket_limit?: number | null; cancellation_cutoff_minutes: number; priority_enabled: boolean; near_turn_threshold: number; notification_enabled: boolean; queue_day_rollover: string }
export interface BusinessHour { id?: string; branch_id: string; weekday: number; open_time?: string | null; close_time?: string | null; closed: boolean }
export interface Holiday { id: string; branch_id: string; date: string; name: string; closed: boolean }
