"use client";

import React from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";

export default function ModelAndPromptConfigPage() {
  return (
    <AdminShell title="Model and Prompt Configuration">
      <SectionCard
        title="Model & Prompt Version Management"
        subtitle="Inspect active LLM providers, models, and prompt versions per agent."
      >
        <UnavailableState endpoint="/api/admin/config/models" />
      </SectionCard>
    </AdminShell>
  );
}
