"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard } from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

interface SchemeItem {
  scheme_id?: string;
  official_name?: string;
  version?: string;
  publication_status?: string;
}

interface ReviewItem {
  review_request_id: string;
  scheme_id: string;
  candidate_version_id: string;
  status: string;
  revision: number;
}

export default function LiveSchemeIntelligencePage() {
  const [schemes, setSchemes] = useState<SchemeItem[]>([]);
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      const sRes = await fetchAdminApi<{ schemes: SchemeItem[] }>("/api/v1/case/schemes");
      if (sRes.status === "ok" && sRes.data) {
        setSchemes(sRes.data.schemes || []);
      }
      const rRes = await fetchAdminApi<{ reviews: ReviewItem[] }>("/api/v1/case/admin/reviews");
      if (rRes.status === "ok" && rRes.data) {
        setReviews(rRes.data.reviews || []);
      } else if (rRes.status === "unauthorized") {
        setNotice("Sign in on the Admin Approval Centre to view pending scheme reviews.");
      }
    })();
  }, []);

  return (
    <AdminShell title="Live Scheme Intelligence">
      <div className="grid gap-4 md:grid-cols-2">
        <SectionCard title={`Published Schemes (${schemes.length})`}>
          {schemes.length === 0 ? (
            <p className="text-xs text-slate-500">No published schemes available.</p>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {schemes.map((s, idx) => (
                <li key={s.scheme_id || idx} className="py-2">
                  <div className="font-semibold text-slate-900">{s.official_name || s.scheme_id}</div>
                  <div className="text-slate-500">{s.version} · {s.publication_status}</div>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title={`Candidate Reviews (${reviews.length})`}>
          {notice ? (
            <p className="text-xs text-amber-700">{notice}</p>
          ) : reviews.length === 0 ? (
            <p className="text-xs text-slate-500">No candidate reviews found.</p>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {reviews.map((r) => (
                <li key={r.review_request_id} className="py-2">
                  <div className="font-semibold text-slate-900">{r.scheme_id} ({r.candidate_version_id})</div>
                  <div className="text-slate-500">{r.review_request_id} · {r.status} · rev {r.revision}</div>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>
    </AdminShell>
  );
}
