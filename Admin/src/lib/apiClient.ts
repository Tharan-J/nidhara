import { getDemoMode } from "@/lib/demoMode";
import { getDemoResponseForPath } from "@/lib/demoFixtures";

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
  invalidateAdminApiCache();
  if (token) {
    window.localStorage.setItem(TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "https://nidhara.onrender.com";

const GET_CACHE_TTL_MS = 10_000;
let cacheEpoch = 0;
const getCache = new Map<string, { expiresAt: number; response: ApiResponse<unknown> }>();
const inFlightGets = new Map<string, Promise<ApiResponse<unknown>>>();

export function invalidateAdminApiCache(): void {
  cacheEpoch += 1;
  getCache.clear();
  inFlightGets.clear();
}

/**
 * Fetches data from the Nidhara FastAPI backend.
 * Never fabricates data: returns explicit 'unavailable', 'unauthorized', or 'error' states
 * when the backend endpoint is not reachable or not yet implemented.
 */
export async function fetchAdminApi<T>(
  path: string,
  options?: RequestInit
): Promise<ApiResponse<T>> {
  if (getDemoMode()) {
    return {
      status: "ok",
      data: getDemoResponseForPath(path, options?.body) as T,
      endpoint: path,
    };
  }
  const url = `${API_BASE_URL}${path}`;
  const token = getAdminToken();
  const method = (options?.method || "GET").toUpperCase();
  if (method !== "GET") {
    invalidateAdminApiCache();
  }
  const bypassCache = options?.cache === "no-store";
  const cacheKey = `live:${token || "anon"}:${path}`;
  const reqEpoch = cacheEpoch;
  if (method === "GET" && !bypassCache) {
    const cached = getCache.get(cacheKey);
    if (cached && cached.expiresAt > Date.now()) {
      return cached.response as ApiResponse<T>;
    }
    const existing = inFlightGets.get(cacheKey);
    if (existing) {
      return existing as Promise<ApiResponse<T>>;
    }
  }

  const exec = (async (): Promise<ApiResponse<T>> => {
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
      if (res.status === 401) {
        setAdminToken(null);
      }
      return {
        status: "unauthorized",
        data: null,
        httpStatus: res.status,
        message: "Access denied. Admin authentication required.",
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
    const okRes: ApiResponse<T> = { status: "ok", data, endpoint: path };
    if (method === "GET" && reqEpoch === cacheEpoch) {
      getCache.set(cacheKey, { expiresAt: Date.now() + GET_CACHE_TTL_MS, response: okRes });
    }
    return okRes;
  } catch {
    return {
      status: "unavailable",
      data: null,
      message: `Unable to reach backend at ${API_BASE_URL}${path}.`,
      endpoint: path,
    };
  } finally {
    if (method === "GET") {
      inFlightGets.delete(cacheKey);
    }
  }
  })();

  if (method === "GET") {
    inFlightGets.set(cacheKey, exec);
  }
  return exec;
}
