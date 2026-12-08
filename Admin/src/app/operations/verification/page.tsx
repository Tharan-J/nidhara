"use client";

import React from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";

export default function VerificationConsolePage() {
  return (
    <AdminShell title="Verification Console (Bravest)">
      <SectionCard
        title="Bravest Verification Results"
        subtitle="Inspect Business ID, Verification Execution ID, Evidence Graph version, findings, severity, challenged relationships, and rework history."
      >
        <UnavailableState endpoint="/api/admin/operations/verification-console" />
      </SectionCard>
    </AdminShell>
  );
}
