"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { SectionCard, UnavailableState } from "@/components/ui/DataState";
import { getAdminToken } from "@/lib/apiClient";
import { useDemoMode } from "@/lib/demoMode";
import {
  fetchAdminDossierDetail,
  fetchAdminDossiers,
  formatLocalTimestamp,
  type AdminDossierItem,
} from "@/lib/monitoringApi";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "https://nidhara.onrender.com";

export default function AdminDossiersPage() {
  const [demo] = useDemoMode();
  const [dossiers, setDossiers] = useState<AdminDossierItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<
    (AdminDossierItem & { dossier?: Record<string, unknown>; version_history?: AdminDossierItem[] }) | null
  >(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (demo) {
      setLoading(false);
      return;
    }
    let active = true;
    (async () => {
      setLoading(true);
      const res = await fetchAdminDossiers({ page: 1, page_size: 25 });
      if (!active) return;
      if (res.status === "ok" && res.data) {
        setDossiers(res.data.dossiers);
        setError(null);
        if (res.data.dossiers.length > 0) {
          setSelectedId(res.data.dossiers[0].dossier_id);
        }
      } else {
        setError(res.message || "Unable to load dossiers.");
      }
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [demo]);

  useEffect(() => {
    if (demo || !selectedId) return;
    let active = true;
    (async () => {
      const res = await fetchAdminDossierDetail(selectedId);
      if (!active) return;
      if (res.status === "ok" && res.data) {
        setDetail(res.data);
      } else {
        setDetail(null);
      }
    })();
    return () => {
      active = false;
    };
  }, [demo, selectedId]);

  const handleDownloadPdf = async (dossierId: string, version: number) => {
    const token = getAdminToken();
    const res = await fetch(`${API_BASE_URL}/api/v1/admin/dossiers/${dossierId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nidhara_dossier_${dossierId}_v${version}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AdminShell title="Loan Dossiers">
      {demo ? (
        <UnavailableState
          title="Demo Mode Active"
          message="Switch to Live Mode to inspect generated lender-friendly PDF dossiers and version history."
        />
      ) : error ? (
        <UnavailableState title="Dossiers Unavailable" message={error} />
      ) : loading ? (
        <p className="text-xs text-slate-500">Loading dossiers...</p>
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <SectionCard title="Generated Dossiers" subtitle={`${dossiers.length} records`}>
            {dossiers.length === 0 ? (
              <p className="text-xs text-slate-500">No dossiers generated yet.</p>
            ) : (
              <div className="divide-y divide-slate-100 text-xs">
                {dossiers.map((d) => (
                  <button
                    key={d.dossier_id}
                    type="button"
                    onClick={() => setSelectedId(d.dossier_id)}
                    className={`w-full py-2.5 text-left ${
                      selectedId === d.dossier_id ? "rounded bg-emerald-50/70 px-2" : ""
                    }`}
                  >
                    <div className="font-semibold text-slate-900">
                      {d.business_name || d.user_id.slice(0, 8)} · v{d.version}
                    </div>
                    <div className="text-slate-500">
                      {d.scheme_code || "General"} · {d.generation_status}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </SectionCard>

          <div className="lg:col-span-2 space-y-5">
            {!detail ? (
              <SectionCard title="Dossier Detail">
                <p className="text-xs text-slate-500">Select a dossier to inspect.</p>
              </SectionCard>
            ) : (
              <SectionCard
                title={`Dossier v${detail.version} (${detail.scheme_code || "General"})`}
                subtitle={`Status: ${detail.generation_status} · Generated: ${formatLocalTimestamp(detail.generated_at || detail.created_at)}`}
              >
                <div className="space-y-3 text-xs">
                  {detail.pdf_available && (
                    <button
                      type="button"
                      onClick={() => handleDownloadPdf(detail.dossier_id, detail.version)}
                      className="rounded-lg bg-[#064E3B] px-3 py-1.5 font-medium text-white hover:bg-[#053b2d]"
                    >
                      Download Lender PDF ({detail.pdf_file_size ? `${Math.round(detail.pdf_file_size / 1024)} KB` : "PDF"})
                    </button>
                  )}
                  <div className="rounded border border-amber-200 bg-amber-50 p-2.5 text-amber-900">
                    Administrative review is separate from lender appraisal and does not imply bank sanction.
                  </div>
                  {detail.dossier?.lsp_narrative ? (
                    <div className="space-y-1 rounded border border-slate-200 bg-slate-50 p-3">
                      <div className="font-semibold text-slate-800">LSP Assessment Summary</div>
                      <p className="text-slate-700">
                        {String((detail.dossier.lsp_narrative as Record<string, unknown>).summary || "—")}
                      </p>
                    </div>
                  ) : null}
                  {detail.version_history && detail.version_history.length > 0 && (
                    <div>
                      <div className="mb-1 font-semibold text-slate-800">Version History</div>
                      <div className="space-y-1">
                        {detail.version_history.map((v) => (
                          <div key={v.dossier_id} className="flex justify-between rounded border border-slate-100 px-2 py-1">
                            <span>v{v.version} · {v.generation_status}</span>
                            <span className="text-slate-500">{formatLocalTimestamp(v.generated_at || v.created_at)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </SectionCard>
            )}
          </div>
        </div>
      )}
    </AdminShell>
  );
}
