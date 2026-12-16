"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { AdminRole, AdminUser, LoginResult } from "./authTypes";
import {
  authenticatePrototypeAdmin,
  clearPrototypeSession,
  getPrototypeSession,
} from "./mockAuth";

interface AuthContextValue {
  user: AdminUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => LoginResult;
  logout: () => void;
  hasRole: (...allowedRoles: AdminRole[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AdminUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const existing = getPrototypeSession();
    setUser(existing?.user ?? null);
    setIsLoading(false);
  }, []);

  const login = useCallback((email: string, password: string): LoginResult => {
    const result = authenticatePrototypeAdmin(email, password);
    if (result.ok) {
      setUser(result.session.user);
    }
    return result;
  }, []);

  const logout = useCallback(() => {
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
