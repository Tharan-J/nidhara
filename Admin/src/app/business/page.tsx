"use client";

import React from "react";
import Link from "next/link";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard } from "@/components/ui/DataState";

const SECTIONS = [
  {
    title: "1.1 Users and Businesses",
    description:
      "Registered users and businesses, onboarding status, and meaningful activity (active, regular, dormant).",
    href: "/business/users",
  },
  {
    title: "1.2 Profile and Evidence Progress",
    description:
      "Profile completion, document processing, transaction normalization, and T1–T4 evidence tier distribution.",
    href: "/business/evidence",
  },
  {
    title: "1.3 Verification and Evidence Quality",
    description:
      "Bravest verification executions, findings by category, rework cycles, and OCR/extraction quality.",
    href: "/business/verification",
  },
  {
    title: "1.4 Scheme Assessment & Eligibility",
    description:
      "Scheme assessments, matching vs non-matching businesses, and rule-based eligibility reasons.",
    href: "/business/schemes",
  },
];

export default function BusinessOverviewPage() {
  return (
    <AdminShell title="Business and Product Overview">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {SECTIONS.map((s) => (
          <SectionCard
            key={s.href}
            title={s.title}
            action={
              <Link
                href={s.href}
                className="text-xs font-medium text-slate-700 hover:text-slate-900 underline"
              >
                Inspect →
              </Link>
            }
          >
            <p className="text-xs text-slate-600">{s.description}</p>
          </SectionCard>
        ))}
      </div>
    </AdminShell>
  );
}
