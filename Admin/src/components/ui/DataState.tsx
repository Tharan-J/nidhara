"use client";

import React from "react";
import { AlertCircle, Database, Lock, RefreshCw } from "lucide-react";

export function KpiCard({
  label,
  value,
  definition,
  period,
  status = "unavailable",
  href,
}: {
  label: string;
  value?: string | number | null;
  definition?: string;
  period?: string;
  status?: "ok" | "unavailable" | "loading" | "error";
  href?: string;
}) {
  const displayValue =
    status === "loading"
      ? "Loading..."
      : status === "ok" && value !== null && value !== undefined
        ? value
        : "—";

  const card = (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm transition-colors hover:border-slate-300">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
          {label}
        </p>
        {status === "unavailable" && (
          <span className="inline-flex items-center rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
            Unavailable
          </span>
        )}
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">
        {displayValue}
      </p>
      {(definition || period) && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-1 text-[11px] text-slate-500">
          {definition && <span>{definition}</span>}
          {period && <span className="font-medium text-slate-400">{period}</span>}
        </div>
      )}
    </div>
  );

  if (href) {
    return (
      <a href={href} className="block focus:outline-none focus:ring-2 focus:ring-slate-400 rounded-lg">
        {card}
      </a>
    );
  }
  return card;
}

export function StatusBadge({
  status,
}: {
  status:
    | "Operational"
    | "Degraded"
    | "Unavailable"
    | "Unknown"
    | "Completed"
    | "Running"
    | "Failed"
    | "Paused"
    | "Pending"
    | "Rework"
    | string;
}) {
  const styles: Record<string, string> = {
    Operational: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Completed: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Running: "bg-blue-50 text-blue-700 border-blue-200",
    Degraded: "bg-amber-50 text-amber-700 border-amber-200",
    Paused: "bg-amber-50 text-amber-700 border-amber-200",
    Rework: "bg-amber-50 text-amber-700 border-amber-200",
    Pending: "bg-slate-100 text-slate-700 border-slate-200",
    Failed: "bg-rose-50 text-rose-700 border-rose-200",
    Unavailable: "bg-slate-100 text-slate-600 border-slate-200",
    Unknown: "bg-slate-100 text-slate-500 border-slate-200",
  };

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${
        styles[status] || "bg-slate-100 text-slate-700 border-slate-200"
      }`}
    >
      {status}
    </span>
  );
}

export function SectionCard({
  title,
  subtitle,
  children,
  action,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
        </div>
        {action && <div>{action}</div>}
      </div>
      <div className="p-5">{children}</div>
    </section>
  );
}

export function UnavailableState({
  title = "Data source unavailable",
  message,
  endpoint,
  onRetry,
}: {
  title?: string;
  message?: string;
  endpoint?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50/70 px-6 py-10 text-center">
      <Database className="h-8 w-8 text-slate-400" />
      <h3 className="mt-3 text-sm font-semibold text-slate-800">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-slate-500">
        {message ||
          "This metric or record set is not yet connected to a live backend endpoint. Unavailable data is never fabricated or shown as zero."}
      </p>
      {endpoint && (
        <code className="mt-2 rounded bg-slate-200/70 px-2 py-0.5 text-[11px] text-slate-700">
          {endpoint}
        </code>
      )}
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-4 inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}

export function AccessDeniedState({ role }: { role: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-rose-200 bg-rose-50/50 px-6 py-12 text-center">
      <Lock className="h-8 w-8 text-rose-500" />
      <h3 className="mt-3 text-sm font-semibold text-slate-900">
        Access Denied
      </h3>
      <p className="mt-1 max-w-md text-xs text-slate-600">
        Your current role (<span className="font-semibold">{role}</span>) does
        not have permission to view this section or perform administrative
        actions here.
      </p>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
      <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
      <span>{message}</span>
    </div>
  );
}
