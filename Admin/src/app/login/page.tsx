"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import "./login.css";
import { useAuth } from "@/lib/auth/AuthProvider";
import { PROTOTYPE_DEMO_CREDENTIALS } from "@/lib/auth/mockAuth";
import { validateReturnTo } from "@/lib/navigation";

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { isAuthenticated, isLoading, login } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [infoNotice, setInfoNotice] = useState<string | null>(null);

  const returnTo = validateReturnTo(searchParams.get("returnTo"), "/admin");

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      router.replace(returnTo);
    }
  }, [isLoading, isAuthenticated, router, returnTo]);

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setInfoNotice(null);

    const result = login(email, password);
    if (result.ok) {
      router.replace(returnTo);
    } else {
      setError(result.error);
    }
  };

  const handleUseDemoCredentials = () => {
    setEmail(PROTOTYPE_DEMO_CREDENTIALS.email);
    setPassword(PROTOTYPE_DEMO_CREDENTIALS.password);
    setError(null);
    setInfoNotice(
      "Demo credentials populated. Review and click Sign In to continue."
    );
  };

  if (isLoading || isAuthenticated) {
    return (
      <div className="nidhara-login-root min-h-screen bg-[#e9ece9] flex items-center justify-center text-xs font-medium text-nidhara-dark">
        {isAuthenticated ? "Redirecting to Admin Dashboard..." : "Loading..."}
      </div>
    );
  }

  return (
    <div className="nidhara-login-root min-h-screen w-full bg-[#073d26] font-jakarta antialiased text-gray-900 flex">
      {/* SplitScreenContainer */}
      <main
        className="w-full min-h-screen bg-[#073d26] overflow-hidden grid grid-cols-1 lg:grid-cols-2"
        data-purpose="split-screen-auth-container"
      >
        {/* LeftBrandPanel */}
        <section
          className="nidhara-left-panel relative flex flex-col justify-between p-8 sm:p-12 overflow-hidden text-white"
          data-purpose="left-brand-panel"
        >
          {/* Subtle concentric ring motif behind headline and phone */}
          <div className="concentric-ring absolute left-1/2 top-[34%] -translate-x-1/2 -translate-y-1/2 w-[300px] h-[300px]" />
          <div className="concentric-ring absolute left-1/2 top-[34%] -translate-x-1/2 -translate-y-1/2 w-[440px] h-[440px]" />
          <div className="concentric-ring absolute left-1/2 top-[34%] -translate-x-1/2 -translate-y-1/2 w-[580px] h-[580px]" />

          {/* Top-left muted tagline */}
          <div className="relative z-10">
            <p className="text-xs sm:text-sm font-medium text-nidhara-mint/75 tracking-wide">
              Monitor app consistency, agent flows, and token usage in real time.
            </p>
          </div>

          {/* Center bold headline */}
          <div className="relative z-10 text-center my-auto pt-8 pb-4">
            <h1 className="text-4xl sm:text-5xl font-bold tracking-tight leading-[1.08] text-white">
              Oversee AI
              <br />
              operations
            </h1>
          </div>

          {/* Smartphone mockup */}
          <div className="relative z-10 flex justify-center items-end mt-2 -mb-16 sm:-mb-20">
            <div
              className="phone-frame w-[250px] sm:w-[270px] bg-[#111827] rounded-[38px] p-2.5 border-[3px] border-[#2a3b32]"
              data-purpose="smartphone-mockup"
            >
              <div className="bg-[#fbf9f4] rounded-[30px] overflow-hidden text-gray-900">
                {/* Dynamic island / notch */}
                <div className="flex justify-center pt-2.5 pb-1.5 bg-white">
                  <div className="w-16 h-4 bg-[#111827] rounded-full" />
                </div>

                {/* App header & Loan Readiness score */}
                <div className="px-4 pt-2 pb-4 bg-white">
                  <div className="flex items-center justify-between text-[10px] text-gray-400 font-medium mb-1">
                    <span>Week 4 · MSME Pulse</span>
                    <span className="inline-flex items-center gap-1 text-nidhara-leaf font-semibold">
                      <span className="w-1.5 h-1.5 rounded-full bg-nidhara-leaf" />
                      Live
                    </span>
                  </div>

                  <div className="flex items-baseline justify-between">
                    <div>
                      <p className="text-[10px] uppercase tracking-wider text-gray-400 font-semibold">
                        Readiness Score
                      </p>
                      <p className="text-2xl font-extrabold text-nidhara-dark tracking-tight">
                        89.4
                        <span className="text-xs font-semibold text-nidhara-leaf ml-0.5">
                          %
                        </span>
                      </p>
                    </div>
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-nidhara-mint text-nidhara-forest">
                      +12.4%
                    </span>
                  </div>

                  {/* Mini bar chart */}
                  <div className="mt-3 flex items-end justify-between gap-1.5 h-16 px-1">
                    <div className="w-full bg-nidhara-mint rounded-t-md h-[42%]" />
                    <div className="w-full bg-nidhara-mint rounded-t-md h-[58%]" />
                    <div className="w-full bg-nidhara-leaf/70 rounded-t-md h-[48%]" />
                    <div className="w-full bg-nidhara-leaf rounded-t-md h-[76%]" />
                    <div className="w-full bg-nidhara-forest rounded-t-md h-[92%]" />
                    <div className="w-full bg-nidhara-leaf rounded-t-md h-[68%]" />
                    <div className="w-full bg-nidhara-mint rounded-t-md h-[54%]" />
                  </div>
                  <div className="flex justify-between text-[8px] text-gray-400 mt-1 px-1">
                    <span>Mon</span>
                    <span>Tue</span>
                    <span>Wed</span>
                    <span>Thu</span>
                    <span>Fri</span>
                    <span>Sat</span>
                    <span>Sun</span>
                  </div>
                </div>

                {/* Dark analytics cards section inside phone */}
                <div className="bg-[#0b1f16] text-white px-4 py-4 space-y-2.5">
                  <div className="flex items-center justify-between text-[10px] text-nidhara-mint/70">
                    <span className="font-medium">MSME Categories</span>
                    <span>Q3</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div className="bg-[#133325] rounded-2xl p-2.5 border border-white/5">
                      <p className="text-[9px] text-nidhara-mint/70">Agri-Trade</p>
                      <p className="text-xs font-bold text-white mt-0.5">₹ 7.85L</p>
                      <span className="inline-block mt-1 text-[8px] text-nidhara-leaf font-semibold">
                        94% Eligible
                      </span>
                    </div>
                    <div className="bg-[#133325] rounded-2xl p-2.5 border border-white/5">
                      <p className="text-[9px] text-nidhara-mint/70">
                        Kirana &amp; Retail
                      </p>
                      <p className="text-xs font-bold text-white mt-0.5">₹ 9.60L</p>
                      <span className="inline-block mt-1 text-[8px] text-nidhara-orange font-semibold">
                        86% Eligible
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* RightAuthPanel */}
        <section
          className="bg-white lg:rounded-l-[32px] flex flex-col justify-between p-8 sm:p-12 lg:p-14"
          data-purpose="right-auth-panel"
        >
          {/* TopHeader */}
          <header className="flex items-center justify-between">
            <Link
              aria-label="Nidhara Home"
              className="inline-flex items-center gap-2.5 group"
              href="/"
            >
              <svg
                aria-hidden="true"
                fill="none"
                height="32"
                viewBox="0 0 36 36"
                width="32"
                xmlns="http://www.w3.org/2000/svg"
              >
                <path
                  d="M7 28V10.5C7 9.67 7.67 9 8.5 9H10.8C11.35 9 11.86 9.3 12.12 9.79L21.5 24.5V10.5C21.5 9.67 22.17 9 23 9H25.5C26.33 9 27 9.67 27 10.5V28C27 28.83 26.33 29.5 25.5 29.5H23.2C22.65 29.5 22.14 29.2 21.88 28.71L12.5 14V28C12.5 28.83 11.83 29.5 11 29.5H8.5C7.67 29.5 7 28.83 7 28Z"
                  fill="#0b5d3b"
                />
                <circle cx="24.2" cy="5.5" fill="#F59A1B" r="2.6" />
                <path
                  d="M16.5 6.8C16.5 4.9 18.2 3.5 20.2 3.8C20.2 5.7 18.5 7.1 16.5 6.8Z"
                  fill="#2E9E3E"
                />
                <path
                  d="M13.2 8.2C12.4 6.6 13.3 4.7 15.1 4.4C15.8 6.1 14.9 7.9 13.2 8.2Z"
                  fill="#2E9E3E"
                />
              </svg>
              <span className="text-xl font-bold tracking-tight text-nidhara-dark">
                Nidhara
              </span>
              <span className="px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider rounded-full bg-nidhara-mint text-nidhara-forest">
                Admin
              </span>
            </Link>

            <button
              type="button"
              onClick={() => {
                setError(null);
                setInfoNotice(
                  "Admin access is controlled. Contact your Tharan J to provision an account."
                );
              }}
              className="inline-flex items-center gap-1.5 text-xs sm:text-sm font-medium text-gray-600 hover:text-nidhara-forest transition-colors"
            >
              <svg
                className="w-4 h-4 text-gray-400"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                viewBox="0 0 24 24"
              >
                <path
                  d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Request Access</span>
            </button>
          </header>

          {/* SignInForm */}
          <div className="w-full max-w-[380px] mx-auto my-auto py-8">
            <h2 className="text-3xl font-bold tracking-tight text-nidhara-dark mb-7">
              Sign In
            </h2>

            {error && (
              <div
                role="alert"
                className="mb-4 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-700"
              >
                {error}
              </div>
            )}

            {infoNotice && !error && (
              <div
                role="status"
                className="mb-4 rounded-2xl border border-nidhara-mint bg-nidhara-mint/50 px-4 py-2.5 text-xs font-medium text-nidhara-forest"
              >
                {infoNotice}
              </div>
            )}

            <form
              className="space-y-4"
              id="nidhara-signin-form"
              onSubmit={handleSubmit}
              noValidate
            >
              {/* Email or Admin ID input */}
              <div>
                <label className="sr-only" htmlFor="admin-email">
                  Email or Admin ID
                </label>
                <input
                  autoComplete="username"
                  className="w-full rounded-full border border-gray-200 bg-white px-5 py-3.5 text-sm text-gray-900 placeholder-gray-400 focus:border-nidhara-forest focus:ring-2 focus:ring-nidhara-forest/15 transition-all outline-none"
                  id="admin-email"
                  name="email"
                  placeholder="Email or Admin ID"
                  required
                  type="text"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>

              {/* Password input with eye toggle */}
              <div className="relative">
                <label className="sr-only" htmlFor="admin-password">
                  Password
                </label>
                <input
                  autoComplete="current-password"
                  className="w-full rounded-full border border-gray-200 bg-white pl-5 pr-12 py-3.5 text-sm text-gray-900 placeholder-gray-400 focus:border-nidhara-forest focus:ring-2 focus:ring-nidhara-forest/15 transition-all outline-none"
                  id="admin-password"
                  name="password"
                  placeholder="Password"
                  required
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <button
                  aria-label="Toggle password visibility"
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 hover:text-nidhara-forest transition-colors p-1"
                  id="toggle-password-btn"
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                >
                  {showPassword ? (
                    <svg
                      className="w-5 h-5"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      viewBox="0 0 24 24"
                    >
                      <path
                        d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                      <path
                        d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  ) : (
                    <svg
                      className="w-5 h-5"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      viewBox="0 0 24 24"
                    >
                      <path
                        d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  )}
                </button>
              </div>

              {/* Forgot password link */}
              <div className="pl-2 pt-0.5 pb-1">
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    setInfoNotice(
                      "Prototype mode: use the Demo Credentials button below to populate admin credentials."
                    );
                  }}
                  className="text-xs font-semibold text-nidhara-forest hover:text-nidhara-leaf transition-colors"
                >
                  Forgot password?
                </button>
              </div>

              {/* Full-width rounded pill Sign In CTA button */}
              <button
                className="nidhara-cta-gradient w-full rounded-full py-3.5 px-6 text-sm font-semibold text-white shadow-md shadow-nidhara-forest/20 flex items-center justify-center gap-2 transition-all active:scale-[0.99]"
                type="submit"
              >
                <svg
                  className="w-4 h-4"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  viewBox="0 0 24 24"
                >
                  <path
                    d="M11 16l-4-4m0 0l4-4m-4 4h14m-5 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h7a3 3 0 013 3v1"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
                <span>Sign In</span>
              </button>

              {/* Prototype Demo Credentials Button */}
              <button
                type="button"
                onClick={handleUseDemoCredentials}
                className="w-full rounded-full border border-nidhara-mint bg-nidhara-mint/40 hover:bg-nidhara-mint/80 py-2.5 px-5 text-xs font-semibold text-nidhara-forest transition-colors"
              >
                Use Demo Credentials
              </button>
            </form>
          </div>

          {/* PanelFooter */}
          <footer className="flex items-center justify-between text-xs text-gray-400">
            <p>© 2026 Nidhara</p>
            <div className="flex items-center gap-5 text-gray-600 font-medium">
              <Link
                className="hover:text-nidhara-forest transition-colors"
                href="/"
              >
                Public Site
              </Link>
              <button
                className="inline-flex items-center gap-1 hover:text-nidhara-forest transition-colors"
                type="button"
              >
                <span>English</span>
                <svg
                  className="w-3.5 h-3.5 text-gray-400"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  viewBox="0 0 24 24"
                >
                  <path
                    d="M19 9l-7 7-7-7"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>
            </div>
          </footer>
        </section>
      </main>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#e9ece9] flex items-center justify-center text-xs font-medium text-[#073d26]">
          Loading sign in...
        </div>
      }
    >
      <LoginFormContent />
    </Suspense>
  );
}
