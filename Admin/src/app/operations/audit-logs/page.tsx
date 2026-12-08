"use client";

import React from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";

export default function AuditLogsPage() {
  return (
    <AdminShell title="Audit Logs">
      <SectionCard
        title="Administrative Audit Trail"
        subtitle="Tracks admin user, action performed, resource affected, timestamp, previous/new values, and result."
      >
        <UnavailableState endpoint="/api/admin/operations/audit-logs" />
      </SectionCard>
    </AdminShell>
  );
}
