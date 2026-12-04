"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { safeNext } from "@/lib/safe-next";
import { AuthError, login } from "@/services/auth";
import { FormField, PasswordField } from "./form-field";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function LoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<{ email?: string; password?: string; form?: string }>({});
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const next: typeof errors = {};
    if (!EMAIL.test(email.trim())) next.email = "Enter a valid email address.";
    if (!password) next.password = "Enter your password.";
    setErrors(next);
    if (Object.keys(next).length) return;

    setLoading(true);
    try {
      await login(email.trim(), password);
      router.replace(safeNext(new URLSearchParams(window.location.search).get("next")));
      router.refresh();
    } catch (err) {
      setErrors({ form: err instanceof AuthError ? err.message : "Couldn't sign in. Please try again." });
      setLoading(false);
    }
  }

  return (
    <div className="bg-card rounded-xl border p-6 shadow-xl shadow-black/20 sm:p-8">
      <h1 className="text-xl font-semibold tracking-tight">Sign in</h1>
      <p className="text-muted-foreground mt-1 text-sm">Welcome back. Enter your details to continue.</p>

      {errors.form && (
        <div role="alert" className="border-bad/30 bg-bad/10 text-bad mt-5 flex items-start gap-2 rounded-md border p-3 text-sm">
          <AlertCircle className="mt-0.5 size-4 shrink-0" /> {errors.form}
        </div>
      )}

      <form onSubmit={submit} noValidate className="mt-6 space-y-4">
        <FormField id="email" label="Email" type="email" autoComplete="email" placeholder="you@company.com" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} />
        <PasswordField
          id="password"
          label="Password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
          extra={<span className="text-muted-foreground text-xs" title="Coming soon">Forgot password?</span>}
        />
        <Button type="submit" className="w-full" disabled={loading}>
          {loading && <Loader2 className="animate-spin" />} {loading ? "Signing in…" : "Sign in"}
        </Button>
      </form>

      <p className="text-muted-foreground mt-6 text-center text-sm">
        New to CloudDesk?{" "}
        <Link href="/register" className="text-primary font-medium hover:underline">Create an account</Link>
      </p>
    </div>
  );
}
