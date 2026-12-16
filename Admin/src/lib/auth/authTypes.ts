/**
 * Prototype-only authentication and role types.
 *
 * NOTE: Frontend-only role checks are for UI presentation and prototype
 * navigation only. Production security requires FastAPI JWT validation and
 * server-side RBAC enforcement.
 */

export type AdminRole = "ADMIN" | "TharanJ" | "SCHEME_REVIEWER" | "EVALUATOR";

export interface AdminUser {
  email: string;
  name: string;
  role: AdminRole;
  isPrototype?: boolean;
}

export interface PrototypeSession {
  user: AdminUser;
  authenticatedAt: string;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export type LoginResult =
  | { ok: true; session: PrototypeSession }
  | { ok: false; error: string };
