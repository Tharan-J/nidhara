import type { PrototypeSession } from "./authTypes";

const SESSION_STORAGE_KEY = "nidhara_prototype_session";

export function getPrototypeSession(): PrototypeSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as PrototypeSession;
    if (!parsed?.user?.email || !parsed?.user?.role) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function savePrototypeSession(session: PrototypeSession): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
}

export function clearPrototypeSession(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(SESSION_STORAGE_KEY);
}
