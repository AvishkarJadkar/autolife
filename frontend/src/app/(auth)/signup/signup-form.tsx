"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Check, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { PasswordInput } from "@/components/auth/password-input";
import { Field, FormError } from "@/components/common/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { meKey } from "@/hooks/use-user";
import { api, ApiError } from "@/lib/api";
import { browserTimezone } from "@/lib/time";
import { cn } from "@/lib/utils";
import type { User } from "@/types";

const MIN_PASSWORD = 10;

export function SignupForm() {
  const router = useRouter();
  const qc = useQueryClient();
  const [form, setForm] = useState({ display_name: "", email: "", password: "" });
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const longEnough = form.password.length >= MIN_PASSWORD;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    setFieldErrors({});
    try {
      const user = await api<User>("/auth/signup", {
        method: "POST",
        body: { ...form, timezone: browserTimezone() },
      });
      qc.setQueryData(meKey, user);
      router.replace("/onboarding");
    } catch (err) {
      if (err instanceof ApiError) {
        setFieldErrors(err.fieldErrors);
        setError(err.code === "validation_error" ? null : err.message);
      } else {
        setError("Something went wrong. Please try again.");
      }
      setPending(false);
    }
  }

  return (
    <div className="grid gap-6">
      <div className="grid gap-1.5">
        <h1 className="font-display text-[2rem] leading-tight">Create your account</h1>
        <p className="text-muted-foreground text-sm">
          One place for your tasks, schedule, notes and goals.
        </p>
      </div>
      <form onSubmit={onSubmit} className="grid gap-4" noValidate>
        <FormError message={error} />
        <Field id="display_name" label="Name" error={fieldErrors.display_name}>
          <Input
            id="display_name"
            autoComplete="name"
            autoFocus
            value={form.display_name}
            onChange={set("display_name")}
            placeholder="What should we call you?"
            aria-invalid={!!fieldErrors.display_name}
          />
        </Field>
        <Field id="email" label="Email" error={fieldErrors.email}>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            value={form.email}
            onChange={set("email")}
            placeholder="you@example.com"
            aria-invalid={!!fieldErrors.email}
          />
        </Field>
        <Field
          id="password"
          label="Password"
          error={fieldErrors.password}
          hint={
            <span className={cn("inline-flex items-center gap-1", longEnough && "text-success")}>
              <Check className={cn("size-3", !longEnough && "opacity-40")} />
              At least {MIN_PASSWORD} characters
            </span>
          }
        >
          <PasswordInput
            id="password"
            autoComplete="new-password"
            value={form.password}
            onChange={set("password")}
            aria-invalid={!!fieldErrors.password}
          />
        </Field>
        <Button
          type="submit"
          size="lg"
          className="mt-1"
          disabled={pending || !form.display_name.trim() || !form.email || !longEnough}
        >
          {pending && <Loader2 className="animate-spin" />}
          Create account
        </Button>
        <p className="text-muted-foreground text-center text-xs">
          By creating an account you agree to the{" "}
          <Link href="/terms" className="text-foreground underline underline-offset-2">
            Terms
          </Link>{" "}
          and{" "}
          <Link href="/privacy" className="text-foreground underline underline-offset-2">
            Privacy Policy
          </Link>
          .
        </p>
      </form>
      <p className="text-muted-foreground text-center text-sm">
        Already have an account?{" "}
        <Link href="/login" className="text-foreground font-medium underline-offset-4 hover:underline">
          Sign in
        </Link>
      </p>
    </div>
  );
}
