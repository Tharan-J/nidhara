"use client";

import React from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";

export default function BudgetConfigPage() {
  return (
    <AdminShell title="Budget Configuration">
      <SectionCard
        title="LLM Budget & Execution Limits"
        subtitle="Inspect maximum LLM calls per execution, max tokens per workflow, and max cost per workflow."
      >
        <UnavailableState endpoint="/api/admin/config/budgets" />
      </SectionCard>
    </AdminShell>
  );
}
