"use client";

import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Input } from "@/components/ui/input";

export function FormField({
  id,
  label,
  error,
  hint,
  extra,
  ...input
}: React.ComponentProps<typeof Input> & { id: string; label: string; error?: string; hint?: string; extra?: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <label htmlFor={id} className="text-sm font-medium">{label}</label>
        {extra}
      </div>
      <Input id={id} aria-invalid={!!error} aria-describedby={error ? `${id}-error` : undefined} {...input} />
      {error ? <p id={`${id}-error`} className="text-bad text-xs">{error}</p> : hint && <p className="text-muted-foreground text-xs">{hint}</p>}
    </div>
  );
}

export function PasswordField(props: Omit<React.ComponentProps<typeof FormField>, "type">) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <FormField {...props} type={show ? "text" : "password"} className="pr-10" />
      <button
        type="button"
        onClick={() => setShow((s) => !s)}
        className="text-muted-foreground hover:text-foreground absolute top-[30px] right-2.5 p-0.5"
        aria-label={show ? "Hide password" : "Show password"}
      >
        {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
      </button>
    </div>
  );
}
