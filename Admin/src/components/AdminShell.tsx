"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useDemoMode } from "@/lib/demoMode";
import { useAuth } from "@/lib/auth/AuthProvider";
import {
  Activity,
  BarChart3,
  Bell,
  Building2,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Cpu,
  DollarSign,
  FileCheck2,
  FileText,
  FlaskConical,
  GitBranch,
  Globe,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  Mic,
  Network,
  ScrollText,
  Settings,
  Shield,
  ShieldCheck,
  Sliders,
  Users,
  Workflow,
} from "lucide-react";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    title: "Control Centre",
    items: [
      { label: "Dashboard", href: "/admin", icon: LayoutDashboard },
      { label: "MSME Management", href: "/business/users", icon: Building2 },
      { label: "Evidence & Verification", href: "/operations/graph", icon: GitBranch },
      { label: "AI Agent Monitoring", href: "/operations/agents", icon: Cpu },
      { label: "Scheme Management", href: "/admin/approvals", icon: ShieldCheck },
      { label: "System & Settings", href: "/operations/health", icon: Settings },
    ],
  },
];

function DemoModeSelector() {
  const [demo, setDemo] = useDemoMode();
  return (
    <div className="flex items-center gap-2">
      {demo && (
        <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-800 border border-amber-300">
          DEMO DATA
        </span>
      )}
      <button
        type="button"
        onClick={() => setDemo(!demo)}
        className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
          demo
            ? "border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100"
            : "border-emerald-700 bg-emerald-900 text-white hover:bg-emerald-800"
        }`}
      >
        {demo ? "Demo Mode" : "Live Mode"}
      </button>
    </div>
  );
}


const SECTION_TABS: Record<string, { label: string; href: string }[]> = {
  "/admin": [
    { label: "Executive Dashboard", href: "/admin" },
    { label: "Business & Product", href: "/business" },
    { label: "Agent Operations", href: "/operations" },
  ],
  "/business/users": [
    { label: "Business Directory", href: "/business/users" },
  ],
  "/operations/graph": [
    { label: "Evidence Graph", href: "/operations/graph" },
    { label: "Financial Evidence", href: "/business/evidence" },
    { label: "Verification Queue", href: "/business/verification" },
    { label: "Verification Console", href: "/operations/verification" },
  ],
  "/operations/agents": [
    { label: "Agent Overview", href: "/operations/agents" },
    { label: "Workflow Monitor", href: "/operations/workflows" },
    { label: "Execution History", href: "/operations/explorer" },
    { label: "Conversation Traces", href: "/operations/conversations" },
    { label: "Voice Operations", href: "/operations/voice-agent" },
  ],
  "/admin/approvals": [
    { label: "Review & Approval", href: "/admin/approvals" },
    { label: "Loan Dossiers", href: "/operations/dossiers" },
    { label: "Scheme Updates", href: "/operations/scheme-intelligence" },
    { label: "Eligibility & Directory", href: "/business/schemes" },
    { label: "What-if Simulator", href: "/operations/simulations" },
  ],
  "/operations/health": [
    { label: "System Health", href: "/operations/health" },
    { label: "AI Usage & Cost", href: "/operations/llm-usage" },
    { label: "Audit Logs", href: "/operations/audit-logs" },
    { label: "Roles & Permissions", href: "/admin/roles" },
    { label: "Models & Prompts", href: "/admin/models" },
    { label: "Budget Settings", href: "/admin/budgets" },
  ],
};

function getPrimarySectionHref(pathname: string): string {
  for (const [sectionHref, tabs] of Object.entries(SECTION_TABS)) {
    if (tabs.some((t) => t.href === pathname)) return sectionHref;
  }
  return "/admin";
}

function getSectionTabs(pathname: string) {
  return SECTION_TABS[getPrimarySectionHref(pathname)] ?? [];
}

export function AdminShell({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [dateRange, setDateRange] = useState("30d");

  const handleLogout = () => {
    logout();
    router.replace("/login");
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside
        className={`sticky top-0 flex h-screen flex-col border-r border-slate-200 bg-white transition-all duration-200 ${
          collapsed ? "w-16" : "w-64"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-200 px-3">
          {!collapsed && (
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-md bg-slate-900 text-xs font-bold text-white">
                N
              </div>
              <div>
                <p className="text-sm font-semibold leading-none text-slate-900">
                  Nidhara
                </p>
                <p className="text-[10px] font-medium text-slate-500">
                  Internal Admin
                </p>
              </div>
            </div>
          )}
          <button
            onClick={() => setCollapsed(!collapsed)}
            aria-label="Toggle sidebar"
            className="rounded p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-5">
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              {!collapsed && (
                <p className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  {group.title}
                </p>
              )}
              <ul className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = getPrimarySectionHref(pathname) === item.href;
                  return (
                    <li key={item.href}>
                      <Link
                        href={item.href}
                        title={collapsed ? item.label : undefined}
                        className={`flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                          active
                            ? "bg-[#064E3B] text-white"
                            : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                        }`}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        {!collapsed && <span>{item.label}</span>}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
      </aside>

      {/* Main content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-10 flex min-h-14 flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 py-2 sm:px-6">
          <h1 className="text-base font-semibold text-slate-900 truncate">
            {title}
          </h1>
          <div className="flex items-center gap-3">
            <DemoModeSelector />
            <select
              value={dateRange}
              onChange={(e) => setDateRange(e.target.value)}
              aria-label="Global date range"
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 focus:border-slate-400 focus:outline-none"
            >
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
              <option value="90d">Last 90 days</option>
              <option value="all">All time</option>
            </select>
            <button
              title="Operational Notifications"
              className="relative rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
            >
              <Bell className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2 border-l border-slate-200 pl-3">
              <div className="h-7 w-7 rounded-full bg-slate-200 flex items-center justify-center text-xs font-semibold text-slate-700">
                {user?.name ? user.name.slice(0, 2).toUpperCase() : "AD"}
              </div>
              <div className="hidden sm:block text-left">
                <p className="text-xs font-medium text-slate-900 leading-none">
                  {user?.name ?? "Admin"}
                </p>
                <p className="text-[10px] text-slate-500">
                  {user?.role ?? "Internal Ops"}
                </p>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                aria-label="Sign out"
                className="ml-1 inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden md:inline">Logout</span>
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 p-6 space-y-6">
          {getSectionTabs(pathname).length > 1 && (
            <nav aria-label="Section tabs" className="flex flex-wrap gap-1 border-b border-[#E2E8F0] pb-2">
              {getSectionTabs(pathname).map((tab) => {
                const isTabActive = pathname === tab.href;
                return (
                  <Link
                    key={tab.href}
                    href={tab.href}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                      isTabActive
                        ? "bg-[#064E3B] text-white"
                        : "text-slate-600 hover:bg-[#ECFDF5] hover:text-[#064E3B]"
                    }`}
                  >
                    {tab.label}
                  </Link>
                );
              })}
            </nav>
          )}{children}</main>
      </div>
    </div>
  );
}
