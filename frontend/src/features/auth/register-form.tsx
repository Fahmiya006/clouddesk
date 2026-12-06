"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { AuthError, register } from "@/services/auth";
import { FormField, PasswordField } from "./form-field";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// 0–4: length, mixed case, number, symbol
function strength(pw: string) {
  if (pw.length < 10) return 0;
  return 1 + Number(/[a-z]/.test(pw) && /[A-Z]/.test(pw)) + Number(/\d/.test(pw)) + Number(/[^A-Za-z0-9]/.test(pw));
}
const strengthText = ["Too short", "Weak", "Fair", "Good", "Strong"];
const strengthColor = ["bg-bad", "bg-bad", "bg-warn", "bg-ok", "bg-ok"];

type Errors = { name?: string; email?: string; password?: string; confirm?: string; form?: string };

export function RegisterForm() {
  const router = useRouter();
  const [form, setForm] = useState({ name: "", email: "", password: "", confirm: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [loading, setLoading] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const score = strength(form.password);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const next: Errors = {};
    if (!form.name.trim()) next.name = "Enter your name.";
    else if (form.name.trim().length > 100) next.name = "Keep it under 100 characters.";
    if (!EMAIL.test(form.email.trim())) next.email = "Enter a valid email address.";
    if (form.password.length < 10) next.password = "Use at least 10 characters.";
    else if (form.password.length > 128) next.password = "Use at most 128 characters.";
    if (form.confirm !== form.password) next.confirm = "Passwords don't match.";
    setErrors(next);
    if (Object.keys(next).length) return;

    setLoading(true);
    try {
      await register(form.name.trim(), form.email.trim(), form.password);
      router.push("/dashboard");
    } catch (err) {
      if (err instanceof AuthError) {
        setErrors({ form: err.message, name: err.fields.full_name, email: err.fields.email, password: err.fields.password });
      } else setErrors({ form: "Couldn't create your account. Please try again." });
      setLoading(false);
    }
  }

  return (
    <div className="bg-card rounded-xl border p-6 shadow-xl shadow-black/20 sm:p-8">
      <h1 className="text-xl font-semibold tracking-tight">Create your account</h1>
      <p className="text-muted-foreground mt-1 text-sm">Free to use. Set up your workspace in a minute.</p>

      {errors.form && (
        <div role="alert" className="border-bad/30 bg-bad/10 text-bad mt-5 flex items-start gap-2 rounded-md border p-3 text-sm">
          <AlertCircle className="mt-0.5 size-4 shrink-0" /> {errors.form}
        </div>
      )}

      <form onSubmit={submit} noValidate className="mt-6 space-y-4">
        <FormField id="name" label="Full name" autoComplete="name" value={form.name} onChange={set("name")} error={errors.name} />
        <FormField id="email" label="Work email" type="email" autoComplete="email" placeholder="you@company.com" value={form.email} onChange={set("email")} error={errors.email} />
        <div>
          <PasswordField id="password" label="Password" autoComplete="new-password" value={form.password} onChange={set("password")} error={errors.password} hint="At least 10 characters." />
          {form.password && (
            <div className="mt-2 flex items-center gap-2" aria-live="polite">
              <div className="flex flex-1 gap-1">
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className={cn("h-1 flex-1 rounded-full", i <= score ? strengthColor[score] : "bg-secondary")} />
                ))}
              </div>
              <span className="text-muted-foreground w-16 text-right text-xs">{strengthText[score]}</span>
            </div>
          )}
        </div>
        <PasswordField id="confirm" label="Confirm password" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} error={errors.confirm} />
        <Button type="submit" className="w-full" disabled={loading}>
          {loading && <Loader2 className="animate-spin" />} {loading ? "Creating account…" : "Create account"}
        </Button>
      </form>

      <p className="text-muted-foreground mt-6 text-center text-sm">
        Already have an account?{" "}
        <Link href="/login" className="text-primary font-medium hover:underline">Sign in</Link>
      </p>
    </div>
  );
}
