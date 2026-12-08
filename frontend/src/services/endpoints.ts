import { api } from "./api";
import type { AdminTicket, AuditLog, Branch, BusinessHour, Counter, DashboardMetrics, Holiday, IssuedTicket, Organization, Page, QueueSettings, Role, Service, StaffPerformance, StaffSession, StaffUser, TicketNotification, TicketStatus, TicketSummary, TokenPair } from "@/types/api";
import { useAuthStore } from "@/stores/auth";

interface BackendService { id: string; name: string; description?: string | null; prefix: string; estimated_minutes: number; waiting_count: number }
interface BackendHour { weekday: number; open_time: string; close_time: string; is_closed: boolean }
interface BackendBranch { id: string; name: string; address: string; timezone: string; phone?: string | null; is_open: boolean; today_hours?: string | null; email_confirmation_available?: boolean; services?: BackendService[]; business_hours: BackendHour[] }
interface BackendTicket extends Omit<TicketSummary, "status"> { status: string }
interface BackendSnapshotTicket extends Omit<TicketSummary, "version"> { version?: number }
interface BackendSnapshot { branch_id: string; generated_at: string; version: number; waiting_count: number; now_serving: BackendSnapshotTicket[]; recent_calls: BackendSnapshotTicket[] }
interface BackendCounter extends Omit<Counter, "status"> { status: "available" | "open" | "busy" | "paused" | "closed" }
interface BackendStaffSession extends Omit<StaffSession, "counter"> { counter: BackendCounter }

function mapBranch(item: BackendBranch): Branch { return { ...item, active: true }; }
function mapService(item: BackendService, branchId?: string): Service { return { id: item.id, branch_id: branchId, name: item.name, prefix: item.prefix, description: item.description, estimated_service_minutes: item.estimated_minutes, waiting_count: item.waiting_count, active: true }; }
function mapTicket(item: BackendTicket): TicketSummary { return { ...item, status: item.status as TicketSummary["status"] }; }
function mapCounter(counter: BackendCounter): Counter { return { ...counter, status: counter.status === "available" ? "open" : counter.status }; }
function mapStaffSession(session: BackendStaffSession): StaffSession { return { ...session, counter: mapCounter(session.counter) }; }

export const publicApi = {
  branches: async (search = "") => { const page = await api.get<Page<BackendBranch>>(`/public/branches?search=${encodeURIComponent(search)}`, { auth: false }); return { ...page, items: page.items.map(mapBranch) } satisfies Page<Branch>; },
  branch: async (id: string) => mapBranch(await api.get<BackendBranch>(`/public/branches/${id}`, { auth: false })),
  services: async (branchId: string) => (await api.get<BackendService[]>(`/public/branches/${branchId}/services`, { auth: false })).map((item) => mapService(item, branchId)),
  issueTicket: (branchId: string, serviceId: string, idempotencyKey: string, confirmationEmail?: string) =>
    api.post<IssuedTicket>(
      `/public/branches/${branchId}/tickets`,
      { service_id: serviceId, confirmation_email: confirmationEmail },
      { auth: false, headers: { "Idempotency-Key": idempotencyKey } },
    ),
  trackTicket: async (ticketId: string, accessToken: string) => mapTicket(await api.get<BackendTicket>(`/public/tickets/${ticketId}`, { auth: false, ticketToken: accessToken })),
  cancelTicket: async (ticketId: string, accessToken: string) => mapTicket(await api.post<BackendTicket>(`/public/tickets/${ticketId}/cancel`, { reason: null }, { auth: false, ticketToken: accessToken })),
  feedback: (ticketId: string, accessToken: string, rating: number, comment?: string) => api.post<void>(`/public/tickets/${ticketId}/feedback`, { rating, comment }, { auth: false, ticketToken: accessToken }),
  ticketNotifications: (ticketId: string, accessToken: string) => api.get<TicketNotification[]>(`/public/tickets/${ticketId}/notifications`, { auth: false, ticketToken: accessToken }),
  subscribePush: (ticketId: string, accessToken: string, subscription: Record<string, unknown>) => api.post<void>(`/public/tickets/${ticketId}/push-subscriptions`, subscription, { auth: false, ticketToken: accessToken }),
  queueSnapshot: async (branchId: string) => {
    const data = await api.get<BackendSnapshot>(`/public/branches/${branchId}/queue`, { auth: false });
    return { ...data, now_serving: data.now_serving.map((item) => ({ ...item, version: item.version ?? item.queue_version })), recent_calls: data.recent_calls.map((item) => ({ ...item, version: item.version ?? item.queue_version })) };
  },
  websocketTicket: (branchId: string) => api.post<{ ticket: string }>(`/public/branches/${branchId}/ws-ticket`, undefined, { auth: false }),
};

export const authApi = {
  login: (email: string, password: string) =>
    api.post<TokenPair>("/auth/login", { email, password }, { auth: false }),
  logout: (refreshToken: string) =>
    api.post<void>("/auth/logout", { refresh_token: refreshToken }, { auth: false }),
  changePassword: (currentPassword: string, newPassword: string) =>
    api.post<{ message: string }>("/auth/change-password", {
      current_password: currentPassword,
      new_password: newPassword,
    }),
};

export const staffApi = {
  branches: () => api.get<Branch[]>("/staff/branches"),
  counters: async (branchId: string) => (await api.get<BackendCounter[]>(`/staff/branches/${branchId}/counters`)).map(mapCounter),
  currentSession: async () => {
    const session = await api.get<BackendStaffSession | null>("/staff/sessions/current");
    return session ? mapStaffSession(session) : null;
  },
  startSession: async (branchId: string, counterId: string) => {
    const session = await api.post<BackendStaffSession>("/staff/shifts", { branch_id: branchId, counter_id: counterId });
    return mapStaffSession(session);
  },
  endSession: (_sessionId: string) => api.post<void>("/staff/shifts/current/end"),
  setCounterStatus: (status: "available" | "paused") => api.put<void>("/staff/counter/status", { status }),
  queue: (_branchId: string) => api.get<TicketSummary[]>("/staff/queue"),
  next: (_sessionId: string, key: string) => api.post<TicketSummary>("/staff/tickets/call-next", undefined, { headers: { "Idempotency-Key": key } }),
  action: (ticket: TicketSummary, action: "recall" | "start" | "complete" | "skip" | "requeue") => api.post<TicketSummary>(`/staff/tickets/${ticket.id}/${action}`, { expected_version: ticket.version }),
  transfer: (ticket: TicketSummary, counterId?: string, serviceId?: string) => api.post<TicketSummary>(`/staff/tickets/${ticket.id}/transfer`, { expected_version: ticket.version, target_counter_id: counterId, target_service_id: serviceId ?? ticket.service_id, reason: "Chuyển quầy theo điều phối" }),
  history: (page = 1) => api.get<Page<TicketSummary>>(`/staff/history?page=${page}&page_size=25`),
  performance: () => api.get<StaffPerformance>("/staff/performance"),
};

interface BackendAdminOrganization extends Omit<Organization, "active"> { active?: boolean; is_active?: boolean }
interface BackendAdminBranch extends Omit<Branch, "active" | "is_open"> { active?: boolean; is_active?: boolean; is_open?: boolean; slug?: string }
interface BackendAdminService extends Omit<Service, "active" | "estimated_service_minutes"> { active?: boolean; is_active?: boolean; estimated_minutes?: number; estimated_service_minutes?: number; code?: string }
interface BackendAdminCounter extends Omit<Counter, "status"> { status: BackendCounter["status"] }
interface BackendAdminUser extends Omit<StaffUser, "active" | "roles" | "branch_ids"> { active?: boolean; is_active?: boolean; roles?: string[]; branch_ids?: string[] }
interface BackendBusinessHour { id?: string; branch_id?: string; weekday: number; open_time?: string | null; close_time?: string | null; closed?: boolean; is_closed?: boolean }
interface BackendHoliday { id: string; branch_id?: string; date?: string; holiday_date?: string; name: string; closed?: boolean; is_closed?: boolean }

function slugify(value: string) {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80) || "chi-nhanh";
}

function codeFrom(value: string, fallback = "DV") {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().replace(/[^A-Z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40) || fallback;
}

function organizationId(explicit?: string) {
  const value = explicit || useAuthStore.getState().user?.organization_id;
  if (!value) throw new Error("Vui lòng chọn tổ chức trước khi thực hiện thao tác này.");
  return value;
}

function mapAdminBranch(item: BackendAdminBranch): Branch {
  const active = item.active ?? item.is_active ?? true;
  return { ...item, address: item.address ?? "", timezone: item.timezone ?? "Asia/Ho_Chi_Minh", active, is_open: item.is_open ?? active };
}

function mapAdminService(item: BackendAdminService): Service {
  return { ...item, estimated_service_minutes: item.estimated_service_minutes ?? item.estimated_minutes ?? 10, active: item.active ?? item.is_active ?? true };
}

function mapAdminUser(item: BackendAdminUser): StaffUser {
  const allowed = new Set<Role>(["super_admin", "organization_admin", "branch_manager", "staff"]);
  return { ...item, active: item.active ?? item.is_active ?? true, roles: (item.roles ?? []).filter((role): role is Role => allowed.has(role as Role)), branch_ids: item.branch_ids ?? [] };
}

export const adminApi = {
  tickets: (branchId: string, page: number, status: TicketStatus | "") => {
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (status) params.set("ticket_status", status);
    return api.get<Page<AdminTicket>>(`/admin/branches/${branchId}/tickets?${params}`);
  },
  metrics: (branchId?: string, range = "7d") => api.get<DashboardMetrics>(`/admin/reports/overview?range=${range}${branchId ? `&branch_id=${branchId}` : ""}`),
  branches: async () => { const page = await api.get<Page<BackendAdminBranch>>("/admin/branches?page_size=100"); return { ...page, items: page.items.map(mapAdminBranch) }; },
  services: async (branchId?: string) => { const page = await api.get<Page<BackendAdminService>>(`/admin/services?page_size=100${branchId ? `&branch_id=${branchId}` : ""}`); return { ...page, items: page.items.map(mapAdminService) }; },
  counters: async (branchId?: string) => { const page = await api.get<Page<BackendAdminCounter>>(`/admin/counters?page_size=100${branchId ? `&branch_id=${branchId}` : ""}`); return { ...page, items: page.items.map(mapCounter) }; },
  auditLogs: (page = 1) => {
    const organization = useAuthStore.getState().user?.organization_id;
    return api.get<Page<AuditLog>>(`/admin/audit-logs?page=${page}&page_size=50${organization ? `&organization_id=${organization}` : ""}`);
  },
  createBranch: async (organization: string | undefined, data: Partial<Branch>) => mapAdminBranch(await api.post<BackendAdminBranch>(`/admin/organizations/${organizationId(organization)}/branches`, { ...data, slug: slugify(data.name ?? "") })),
  updateBranch: async (id: string, data: Partial<Branch>) => mapAdminBranch(await api.patch<BackendAdminBranch>(`/admin/branches/${id}`, data)),
  createService: async (organization: string | undefined, data: Partial<Service>) => mapAdminService(await api.post<BackendAdminService>(`/admin/organizations/${organizationId(organization)}/services`, { code: codeFrom(`${data.prefix ?? "DV"}_${data.name ?? ""}`), name: data.name, description: data.description ?? "", prefix: (data.prefix ?? "A").toUpperCase().slice(0, 4), estimated_minutes: data.estimated_service_minutes ?? 10, default_priority: data.default_priority ?? 0 })),
  updateService: async (id: string, data: Partial<Service>) => mapAdminService(await api.patch<BackendAdminService>(`/admin/services/${id}`, data)),
  createCounter: async (branchId: string, data: Partial<Counter> & { service_ids?: string[] }) => mapCounter(await api.post<BackendAdminCounter>(`/admin/branches/${branchId}/counters`, { name: data.name, code: codeFrom(data.code ?? "QUAY", "QUAY").slice(0, 30), service_ids: data.service_ids ?? [] })),
  updateCounter: async (id: string, data: Partial<Counter>) => mapCounter(await api.patch<BackendAdminCounter>(`/admin/counters/${id}`, data)),
  organizations: async () => { const page = await api.get<Page<BackendAdminOrganization>>("/admin/organizations?page_size=100"); return { ...page, items: page.items.map((item) => ({ ...item, active: item.active ?? item.is_active ?? true })) }; },
  createOrganization: async (data: Partial<Organization>) => { const item = await api.post<BackendAdminOrganization>("/admin/organizations", { ...data, slug: slugify(data.slug || data.name || "to-chuc") }); return { ...item, active: item.active ?? item.is_active ?? true }; },
  updateOrganization: async (id: string, data: Partial<Organization>) => { const item = await api.patch<BackendAdminOrganization>(`/admin/organizations/${id}`, data); return { ...item, active: item.active ?? item.is_active ?? true }; },
  users: async () => { const page = await api.get<Page<BackendAdminUser>>("/admin/users?page_size=100"); return { ...page, items: page.items.map(mapAdminUser) }; },
  inviteUser: async (organization: string | undefined, data: { email: string; full_name: string; password: string; role: string; branch_id?: string }) => mapAdminUser(await api.post<BackendAdminUser>(`/admin/organizations/${organizationId(organization)}/users`, data)),
  updateUser: async (id: string, data: Partial<StaffUser>) => mapAdminUser(await api.patch<BackendAdminUser>(`/admin/users/${id}`, data)),
  settings: (branchId: string) => api.get<QueueSettings>(`/admin/branches/${branchId}/settings`),
  updateSettings: (branchId: string, data: Partial<QueueSettings>) => api.patch<QueueSettings>(`/admin/branches/${branchId}/settings`, data),
  businessHours: async (branchId: string) => (await api.get<BackendBusinessHour[]>(`/admin/branches/${branchId}/business-hours`)).map((item) => ({ ...item, branch_id: item.branch_id ?? branchId, closed: item.closed ?? item.is_closed ?? false })),
  updateBusinessHours: async (branchId: string, data: BusinessHour[]) => (await api.put<BackendBusinessHour[]>(`/admin/branches/${branchId}/business-hours`, data.map((item) => ({ weekday: item.weekday, open_time: item.open_time, close_time: item.close_time, is_closed: item.closed })))).map((item) => ({ ...item, branch_id: item.branch_id ?? branchId, closed: item.closed ?? item.is_closed ?? false })),
  holidays: async (branchId: string) => (await api.get<BackendHoliday[]>(`/admin/branches/${branchId}/holidays`)).map((item) => ({ id: item.id, branch_id: item.branch_id ?? branchId, date: item.date ?? item.holiday_date ?? "", name: item.name, closed: item.closed ?? item.is_closed ?? true })),
  createHoliday: async (branchId: string, data: Pick<Holiday, "date" | "name" | "closed">) => { const item = await api.post<BackendHoliday>(`/admin/branches/${branchId}/holidays`, { holiday_date: data.date, name: data.name, is_closed: data.closed }); return { id: item.id, branch_id: item.branch_id ?? branchId, date: item.date ?? item.holiday_date ?? data.date, name: item.name, closed: item.closed ?? item.is_closed ?? data.closed }; },
  exportReport: (format: "csv" | "xlsx", range: string, branchId?: string) => {
    const params = new URLSearchParams({ format, range });
    const organization = useAuthStore.getState().user?.organization_id;
    if (organization) params.set("organization_id", organization);
    if (branchId) params.set("branch_id", branchId);
    return api.download(`/admin/reports/export?${params}`);
  },
};
