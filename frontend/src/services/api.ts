import { useAuthStore } from "@/stores/auth";
import type { ApiErrorBody, TokenPair } from "@/types/api";

const API_URL = (import.meta.env.VITE_API_URL?.trim() || "/api/v1").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public body?: ApiErrorBody) {
    super(message);
    this.name = "ApiError";
  }
}

let refreshRequest: Promise<string> | null = null;

async function refreshAccessToken() {
  const refreshToken = useAuthStore.getState().refreshToken;
  if (!refreshToken) throw new ApiError(401, "AUTH_REQUIRED", "Phiên đăng nhập đã hết hạn");
  if (!refreshRequest) {
    refreshRequest = fetch(`${API_URL}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    })
      .then(async (response) => {
        if (!response.ok) throw new ApiError(response.status, "REFRESH_FAILED", "Không thể làm mới phiên đăng nhập");
        const session = (await response.json()) as TokenPair;
        if (useAuthStore.getState().refreshToken !== refreshToken) {
          throw new ApiError(401, "SESSION_CHANGED", "Phiên đăng nhập đã thay đổi");
        }
        useAuthStore.getState().setSession(session);
        return session.access_token;
      })
      .catch((error) => {
        if (
          error instanceof ApiError && (error.status === 401 || error.status === 403)
          && useAuthStore.getState().refreshToken === refreshToken
        ) {
          useAuthStore.getState().clearSession();
        }
        throw error;
      })
      .finally(() => { refreshRequest = null; });
  }
  return refreshRequest;
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  auth?: boolean;
  ticketToken?: string;
  retryAuth?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, auth = true, ticketToken, retryAuth = true, headers: suppliedHeaders, ...init } = options;
  const headers = new Headers(suppliedHeaders);
  if (body !== undefined && !(body instanceof FormData)) headers.set("Content-Type", "application/json");
  const { accessToken: token, user } = useAuthStore.getState();
  if (auth && token) headers.set("Authorization", `Bearer ${token}`);
  if (ticketToken) headers.set("X-Ticket-Access-Token", ticketToken);
  headers.set("Accept", "application/json");

  const response = await fetch(`${API_URL}${path}`, { ...init, headers, body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body) });
  if (response.status === 401 && auth && retryAuth && useAuthStore.getState().refreshToken) {
    if (user?.id !== useAuthStore.getState().user?.id) {
      throw new ApiError(401, "SESSION_CHANGED", "Phiên đăng nhập đã thay đổi");
    }
    if (token === useAuthStore.getState().accessToken) await refreshAccessToken();
    return request<T>(path, { ...options, retryAuth: false });
  }
  if (!response.ok) {
    const errorBody = (await response.json().catch(() => ({}))) as ApiErrorBody;
    const detail = typeof errorBody.detail === "string" ? errorBody.detail : errorBody.error?.message ?? errorBody.message;
    throw new ApiError(response.status, errorBody.error?.code ?? errorBody.code ?? `HTTP_${response.status}`, detail ?? "Yêu cầu không thành công", errorBody);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) => request<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) => request<T>(path, { ...options, method: "POST", body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) => request<T>(path, { ...options, method: "PUT", body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) => request<T>(path, { ...options, method: "PATCH", body }),
  delete: <T>(path: string, options?: RequestOptions) => request<T>(path, { ...options, method: "DELETE" }),
  download: async function download(path: string, retryAuth = true): Promise<{ blob: Blob; filename?: string }> {
    const { accessToken: token, user } = useAuthStore.getState();
    const response = await fetch(`${API_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (response.status === 401 && retryAuth && useAuthStore.getState().refreshToken) {
      if (user?.id !== useAuthStore.getState().user?.id) {
        throw new ApiError(401, "SESSION_CHANGED", "Phiên đăng nhập đã thay đổi");
      }
      if (token === useAuthStore.getState().accessToken) await refreshAccessToken();
      return download(path, false);
    }
    if (!response.ok) throw new ApiError(response.status, `HTTP_${response.status}`, "Không thể tải báo cáo");
    const filename = response.headers.get("Content-Disposition")?.match(/filename="?([^";]+)"?/)?.[1];
    return { blob: await response.blob(), ...(filename ? { filename } : {}) };
  },
  url: API_URL,
};
