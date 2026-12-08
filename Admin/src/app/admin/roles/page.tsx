"use client";

import React from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";

export default function RolesAndPermissionsPage() {
  return (
    <AdminShell title="Admin User & Role Management">
      <SectionCard
        title="Roles and Permissions"
        subtitle="Manage internal administrator roles and access-control policies."
      >
        <UnavailableState endpoint="/api/admin/roles" />
      </SectionCard>
    </AdminShell>
  );
}
