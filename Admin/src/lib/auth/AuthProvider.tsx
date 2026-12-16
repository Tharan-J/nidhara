"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { getAdminToken, setAdminToken } from "@/lib/apiClient";
import { getDemoMode } from "@/lib/demoMode";
import type { AdminRole, AdminUser, LoginResult, PrototypeSession } from "./authTypes";
import {
  clearPrototypeSession,
  getPrototypeSession,
  savePrototypeSession,
} from "./mockAuth";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "https://nidhara.onrender.com";

interface AuthContextValue {
  user: AdminUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<LoginResult>;
  logout: () => Promise<void>;
  hasRole: (...allowedRoles: AdminRole[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AdminUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function hydrate() {
      if (getDemoMode()) {
        const existing = getPrototypeSession();
        if (active) {
          setUser(existing?.user ?? null);
          setIsLoading(false);
        }
        return;
      }

      const token = getAdminToken();
      if (!token) {
        clearPrototypeSession();
        if (active) {
          setUser(null);
          setIsLoading(false);
        }
        return;
      }

      try {
        const res = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
        });
        if (!res.ok) {
          setAdminToken(null);
          clearPrototypeSession();
          if (active) setUser(null);
        } else {
          const me = (await res.json()) as { email: string; name: string; role: AdminRole };
          const nextUser: AdminUser = {
            email: me.email,
            name: me.name || "Nidhara Admin",
            role: me.role || "ADMIN",
            isPrototype: false,
          };
          savePrototypeSession({
            user: nextUser,
            authenticatedAt: new Date().toISOString(),
          });
          if (active) setUser(nextUser);
        }
      } catch {
        // Backend unreachable; keep local session metadata only if token exists
        const existing = getPrototypeSession();
        if (active) setUser(existing?.user ?? null);
      } finally {
        if (active) setIsLoading(false);
      }
    }
    hydrate();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<LoginResult> => {
    const cleanEmail = email.trim();
    if (!cleanEmail || !password) {
      return {
        ok: false,
        error: "Please enter both your email and password.",
      };
    }

    if (getDemoMode()) {
      const session: PrototypeSession = {
        user: {
          email: cleanEmail.toLowerCase(),
          name: "Demo Reviewer",
          role: "ADMIN",
          isPrototype: true,
        },
        authenticatedAt: new Date().toISOString(),
      };
      savePrototypeSession(session);
      setUser(session.user);
      return { ok: true, session };
    }

    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: cleanEmail, password }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        return {
          ok: false,
          error:
            (body as { detail?: string }).detail ||
            `Authentication failed (HTTP ${res.status}).`,
        };
      }
      const token = (body as { access_token?: string }).access_token;
      const u = (body as { user?: { email?: string; name?: string; role?: AdminRole } }).user;
      if (!token || !u?.email) {
        return { ok: false, error: "Invalid authentication response from server." };
      }

      setAdminToken(token);
      const session: PrototypeSession = {
        user: {
          email: u.email,
          name: u.name || "Nidhara Admin",
          role: u.role || "ADMIN",
          isPrototype: false,
        },
        authenticatedAt: new Date().toISOString(),
      };
      savePrototypeSession(session);
      setUser(session.user);
      return { ok: true, session };
    } catch {
      return {
        ok: false,
        error: `Unable to reach authentication server at ${API_BASE_URL}.`,
      };
    }
  }, []);

  const logout = useCallback(async () => {
    const token = getAdminToken();
    if (token && !getDemoMode()) {
      fetch(`${API_BASE_URL}/api/v1/auth/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => {});
    }
    setAdminToken(null);
    clearPrototypeSession();
    setUser(null);
  }, []);

  const hasRole = useCallback(
    (...allowedRoles: AdminRole[]) => {
      if (!user) return false;
      return allowedRoles.includes(user.role);
    },
    [user]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      isLoading,
      login,
      logout,
      hasRole,
    }),
    [user, isLoading, login, logout, hasRole]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
