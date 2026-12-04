"use client";

import { apiFetch, resetSessionCache } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { USE_API } from "@/lib/config";

// Login, registration and logout.
// API mode: the backend sets HttpOnly cookies. We never store tokens in JavaScript or localStorage.
// Demo mode: pretends, so the screens can be tried without a backend.

export class AuthError extends Error {
  constructor(message: string, public fields: Record<string, string> = {}) {
    super(message);
  }
}

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

function asAuthError(e: unknown, fallback: string) {
  if (e instanceof ApiError) {
    if (e.status === 401) return new AuthError("Email or password is incorrect.");
    if (e.status === 409) return new AuthError("An account with this email already exists.");
    return new AuthError(e.status === 422 ? "Please check the highlighted fields." : e.message || fallback, e.fields);
  }
  return new AuthError(fallback);
}

export async function login(email: string, password: string) {
  if (!USE_API) {
    await wait(700);
    if (password.includes("wrong")) throw new AuthError("Email or password is incorrect.");
    return;
  }
  try {
    await apiFetch("/auth/login", { method: "POST", json: { email, password } });
    resetSessionCache();
  } catch (e) {
    throw asAuthError(e, "Couldn't sign in. Please try again.");
  }
}

export async function register(full_name: string, email: string, password: string) {
  if (!USE_API) {
    await wait(900);
    if (email.toLowerCase().startsWith("taken@")) throw new AuthError("An account with this email already exists.");
    return;
  }
  try {
    await apiFetch("/auth/register", { method: "POST", json: { full_name, email, password } });
    // Registration creates the account; sign in to get the cookies.
    await apiFetch("/auth/login", { method: "POST", json: { email, password } });
    resetSessionCache();
  } catch (e) {
    throw asAuthError(e, "Couldn't create your account. Please try again.");
  }
}

export async function logout() {
  if (USE_API) await apiFetch("/auth/logout", { method: "POST" }).catch(() => {});
  resetSessionCache();
  window.location.href = "/login";
}
