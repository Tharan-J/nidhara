export interface ApiResponse<T> {
  status: "ok" | "unavailable" | "error" | "unauthorized" | "conflict";
  data: T | null;
  httpStatus?: number;
  message?: string;
  endpoint?: string;
}

const TOKEN_KEY = "nidhara_admin_token";

export function getAdminToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setAdminToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

/**
 * Fetches data from the Nidhara FastAPI backend.
 * Never fabricates data: returns explicit 'unavailable', 'unauthorized', or 'error' states
 * when the backend endpoint is not reachable or not yet implemented.
 */
export async function fetchAdminApi<T>(
  path: string,
  options?: RequestInit
): Promise<ApiResponse<T>> {
  const url = `${API_BASE_URL}${path}`;
  const token = getAdminToken();
  try {
    const res = await fetch(url, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options?.headers || {}),
      },
      cache: "no-store",
    });

    if (res.status === 401 || res.status === 403) {
      return {
        status: "unauthorized",
        data: null,
        httpStatus: res.status,
        message: "Access denied. Admin authorization required.",
        endpoint: path,
      };
    }

    if (res.status === 409) {
      return {
        status: "conflict",
        data: null,
        httpStatus: 409,
        message: "Stale review revision (HTTP 409 Conflict). Refresh and retry.",
        endpoint: path,
      };
    }

    if (res.status === 404 || res.status === 501) {
      return {
        status: "unavailable",
        data: null,
        message: `Endpoint ${path} is not yet available on the backend.`,
        endpoint: path,
      };
    }

    if (!res.ok) {
      return {
        status: "error",
        data: null,
        message: `Backend returned HTTP ${res.status}`,
        endpoint: path,
      };
    }

    const data = (await res.json()) as T;
    return { status: "ok", data, endpoint: path };
  } catch {
    return {
      status: "unavailable",
      data: null,
      message: `Unable to reach backend at ${API_BASE_URL}${path}.`,
      endpoint: path,
    };
  }
}
