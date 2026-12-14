"use client";

import { CheckCircle2, Loader2, MailWarning } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";

type State = { kind: "idle" } | { kind: "pending" } | { kind: "done" } | { kind: "error"; message: string };

/**
 * Confirms an address from the link in a verification email. It asks for a click rather than
 * confirming on load, so mail scanners that open links can't confirm on the owner's behalf.
 */
export function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const [state, setState] = useState<State>(
    token ? { kind: "idle" } : { kind: "error", message: "This link is incomplete. Open it again from the email." },
  );

  async function confirm() {
    setState({ kind: "pending" });
    try {
      await api("/auth/verify-email", { method: "POST", body: { token } });
      setState({ kind: "done" });
    } catch (err) {
      setState({
        kind: "error",
        message: err instanceof ApiError ? err.message : "Something went wrong. Please try again.",
      });
    }
  }

  if (state.kind === "done") {
    return (
      <div className="grid gap-4 text-center">
        <CheckCircle2 className="mx-auto size-8 text-emerald-600 dark:text-emerald-400" />
        <h1 className="text-xl font-semibold tracking-tight">Email address confirmed</h1>
        <p className="text-muted-foreground text-sm">
          You can now turn on email notifications in Settings → Preferences.
        </p>
        <Button asChild>
          <Link href="/settings?tab=preferences">Open settings</Link>
        </Button>
      </div>
    );
  }

  if (state.kind === "error") {
    return (
      <div className="grid gap-4 text-center">
        <MailWarning className="text-muted-foreground mx-auto size-8" />
        <h1 className="text-xl font-semibold tracking-tight">Couldn&apos;t confirm your email</h1>
        <p className="text-muted-foreground text-sm" role="alert">
          {state.message} You can send a new link from Settings → Preferences.
        </p>
        <Button asChild variant="outline">
          <Link href="/settings?tab=preferences">Open settings</Link>
        </Button>
      </div>
    );
  }

  return (
    <div className="grid gap-4 text-center">
      <h1 className="text-xl font-semibold tracking-tight">Confirm your email address</h1>
      <p className="text-muted-foreground text-sm">
        Confirm that this address is yours to receive Autolife notifications there.
      </p>
      <Button size="lg" onClick={confirm} disabled={state.kind === "pending"}>
        {state.kind === "pending" && <Loader2 className="animate-spin" />}
        Confirm email address
      </Button>
    </div>
  );
}
