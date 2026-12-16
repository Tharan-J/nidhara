"use client";

import React, { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { AccessDeniedState } from "@/components/ui/DataState";
import { useAuth } from "@/lib/auth/AuthProvider";
import type { AdminRole } from "@/lib/auth/authTypes";

interface AuthGuardProps {
  children: React.ReactNode;
  allowedRoles?: AdminRole[];
}

export function AuthGuard({ children, allowedRoles }: AuthGuardProps) {
  const { user, isAuthenticated, isLoading, hasRole } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      const target =
        pathname && pathname !== "/login"
          ? `/login?returnTo=${encodeURIComponent(pathname)}`
          : "/login";
      router.replace(target);
    }
  }, [isLoading, isAuthenticated, pathname, router]);

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F9F8] text-xs font-medium text-slate-500">
        Verifying session...
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return null;
  }

  if (allowedRoles && allowedRoles.length > 0 && !hasRole(...allowedRoles)) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F9F8] p-6">
        <AccessDeniedState role={user.role} />
      </div>
    );
  }

  return <>{children}</>;
}
