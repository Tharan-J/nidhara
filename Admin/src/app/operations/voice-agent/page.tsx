"use client";

import React, { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import {
  KpiCard,
  SectionCard,
  UnavailableState,
} from "@/components/ui/DataState";
import { fetchAdminApi } from "@/lib/apiClient";

export default function IntakeVoiceAgentPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [status, setStatus] = useState<"ok" | "unavailable" | "error">(
    "unavailable"
  );

  const load = async () => {
    setLoading(true);
    const res = await fetchAdminApi<Record<string, unknown>>(
      "/api/admin/operations/voice-agent"
    );
    if (res.status === "ok" && res.data) {
      setData(res.data);
      setStatus("ok");
    } else {
      setData(null);
      setStatus(res.status === "error" ? "error" : "unavailable");
    }
    setLoading(false);
  };

  useEffect(() => {
    load();
  }, []);

  const kpiStatus = loading ? "loading" : status;

  return (
    <AdminShell title="Intake Voice Agent Monitoring">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Onboarding Sessions"
          value={data?.onboarding_sessions as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="STT / TTS Requests"
          value={data?.stt_tts_requests as number | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Avg Response Latency"
          value={data?.avg_latency_ms as string | undefined}
          status={kpiStatus}
        />
        <KpiCard
          label="Voice Failures"
          value={data?.voice_failures as number | undefined}
          status={kpiStatus}
        />
      </div>

      <SectionCard
        title="Voice Execution History & Language Usage"
        subtitle="Tracks profile/document collection, STT & TTS activity, language distribution, and model info. Private conversation transcripts are not exposed."
      >
        <UnavailableState
          endpoint="/api/admin/operations/voice-agent"
          onRetry={load}
        />
      </SectionCard>
    </AdminShell>
  );
}
