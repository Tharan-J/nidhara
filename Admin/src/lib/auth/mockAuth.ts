import type { LoginResult, PrototypeSession } from "./authTypes";

/**
 * PROTOTYPE-ONLY STATIC AUTHENTICATION SERVICE.
 *
 * Replace this module with real FastAPI `/api/v1/auth/login` and
 * `/api/v1/auth/me` calls when backend authentication is implemented.
 */

const SESSION_STORAGE_KEY = "nidhara_prototype_session";

const PROTOTYPE_ADMIN_EMAIL = "admin@nidhara.in";
const PROTOTYPE_ADMIN_PASSWORD = "Nidhara@123";

/**
 * Exposed solely for the Login page "Use Demo Credentials" button.
 * Do not reference this outside the login page.
 */
export const PROTOTYPE_DEMO_CREDENTIALS = {
  email: PROTOTYPE_ADMIN_EMAIL,
  password: PROTOTYPE_ADMIN_PASSWORD,
} as const;

export function authenticatePrototypeAdmin(
  email: string,
  password: string
): LoginResult {
  const normalizedEmail = email.trim().toLowerCase();
  if (!normalizedEmail || !password) {
    return {
      ok: false,
      error: "Please enter both your email/Admin ID and password.",
    };
  }

  if (
    normalizedEmail !== PROTOTYPE_ADMIN_EMAIL ||
    password !== PROTOTYPE_ADMIN_PASSWORD
  ) {
    return {
      ok: false,
      error: "Invalid email or password. Please check your credentials.",
    };
  }

  const session: PrototypeSession = {
    user: {
      email: PROTOTYPE_ADMIN_EMAIL,
      name: "Tharan J",
      role: "TharanJ",
      isPrototype: true,
    },
    authenticatedAt: new Date().toISOString(),
  };

  savePrototypeSession(session);
  return { ok: true, session };
}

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
