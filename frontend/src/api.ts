export type Me = { username: string; role: string; manager: boolean; admin: boolean };
export type Paged<T> = { items: T[]; total: number };

const CSRF = { "X-CS-Action": "dashboard" };

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...CSRF, ...(options.headers || {}) },
    ...options,
  });
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body?.error?.message || body?.detail || "Request failed");
  return body as T;
}

const qs = (params: Record<string, unknown> = {}) =>
  new URLSearchParams(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
      .map(([k, v]) => [k, String(v)]),
  ).toString();

const get = <T>(path: string) => request<T>(path);
const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) });
const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PATCH", body: JSON.stringify(body) });

export const api = {
  me: () => get<Me>("/api/v2/me"),
  login: (username: string, password: string) =>
    post<{ ok: boolean }>("/api/v2/auth/login", { username, password }),
  logout: () => post<{ ok: boolean }>("/api/v2/auth/logout", {}),
  overview: (hours: string) => get<any>(`/api/v2/overview?hours=${hours}`),
  analytics: (hours: string) => get<any>(`/api/v2/analytics?hours=${hours}`),
  events: (params: Record<string, unknown>) => get<Paged<any>>(`/api/v2/events?${qs(params)}`),
  event: (id: number) => get<any>(`/api/v2/events/${id}`),
  alerts: (params: Record<string, unknown>) => get<Paged<any>>(`/api/v2/alerts?${qs(params)}`),
  alert: (id: number) => get<any>(`/api/v2/alerts/${id}`),
  updateAlert: (id: number, body: unknown) => patch<any>(`/api/v2/alerts/${id}`, body),
  rules: () => get<any[]>("/api/v2/rules"),
  updateRule: (code: string, body: unknown) => patch<any>(`/api/v2/rules/${code}`, body),
  users: () => get<any[]>("/api/v2/users"),
  createUser: (body: { username: string; password: string; role: string }) =>
    post<any>("/api/v2/users", body),
  editUser: (id: number, body: { role?: string; active?: boolean }) =>
    patch<any>(`/api/v2/users/${id}`, body),
  resetUser: (id: number, password: string) =>
    post<any>(`/api/v2/users/${id}/reset`, { password }),
  audit: () => get<any[]>("/api/v2/audit"),
  profile: () => get<any>("/api/v2/profile"),
  profileActivity: () => get<any[]>("/api/v2/profile/activity"),
  changePassword: (current: string, password: string) =>
    post<{ ok: boolean }>("/api/v2/profile/password", { current, password }),
};
