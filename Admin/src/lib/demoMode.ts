"use client";

import { useEffect, useState } from "react";

const DEMO_KEY = "nidhara_admin_demo_mode";
const DEMO_EVENT = "nidhara-demo-mode-change";

export function getDemoMode(): boolean {
  if (typeof window === "undefined") return false;
  return window.localStorage.getItem(DEMO_KEY) === "true";
}

export function setDemoMode(enabled: boolean): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(DEMO_KEY, enabled ? "true" : "false");
  window.dispatchEvent(new CustomEvent(DEMO_EVENT, { detail: enabled }));
}

export function useDemoMode(): [boolean, (enabled: boolean) => void] {
  const [demo, setDemo] = useState(false);

  useEffect(() => {
    setDemo(getDemoMode());
    const handler = (e: Event) => {
      const custom = e as CustomEvent<boolean>;
      setDemo(Boolean(custom.detail));
    };
    window.addEventListener(DEMO_EVENT, handler);
    return () => window.removeEventListener(DEMO_EVENT, handler);
  }, []);

  return [demo, setDemoMode];
}
