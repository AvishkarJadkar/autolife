"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { PasswordInput } from "@/components/auth/password-input";
import { Field } from "@/components/common/field";
import { SettingsCard } from "@/components/settings/section";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";

export function AccountSection() {
  const user = useCurrentUser();
  return (
    <div className="grid gap-6">
      <SettingsCard title="Account">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-muted-foreground text-xs">Email</dt>
            <dd>{user.email}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground text-xs">Member since</dt>
            <dd>{new Date(user.created_at).toLocaleDateString(undefined, { dateStyle: "long" })}</dd>
          </div>
        </dl>
      </SettingsCard>
      <SettingsCard
        title="Your data"
        description="Download a copy of everything Autolife stores about you: tasks, calendar, journal (also as Markdown), goals, memories, conversations, automations and the activity log. Passwords and access tokens are never included."
      >
        <div>
          <ExportButton />
        </div>
      </SettingsCard>
      <SettingsCard
        title="Delete account"
        description="Permanently delete your account and everything in it. This cannot be undone. Download your data first if you want to keep it."
        className="border-destructive/30"
      >
        <div>
          <DeleteAccountDialog />
        </div>
      </SettingsCard>
    </div>
  );
}

function ExportButton() {
  const [pending, setPending] = useState(false);

  async function download() {
    setPending(true);
    try {
      const res = await fetch("/api/v1/me/export", { credentials: "same-origin" });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.error?.message ?? "Couldn't prepare your export. Please try again.");
      }
      const blob = await res.blob();
      const name =
        /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "autolife-export.zip";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast.success("Your data is downloading.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Couldn't prepare your export.");
    } finally {
      setPending(false);
    }
  }

  return (
    <Button variant="outline" onClick={download} disabled={pending}>
      {pending && <Loader2 className="animate-spin" />}
      {pending ? "Preparing…" : "Download my data"}
    </Button>
  );
}

function DeleteAccountDialog() {
  const router = useRouter();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onDelete() {
    setPending(true);
    setError(null);
    try {
      await api("/me", { method: "DELETE", body: { password, confirm } });
      qc.clear();
      toast.success("Your account has been deleted.");
      router.replace("/signup");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't delete your account.");
      setPending(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        setOpen(o);
        if (!o) {
          setPassword("");
          setConfirm("");
          setError(null);
        }
      }}
    >
      <DialogTrigger asChild>
        <Button variant="destructive">Delete account…</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete your account?</DialogTitle>
          <DialogDescription>
            All of your data will be permanently removed. This cannot be undone.
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <Field id="del-password" label="Password" error={error ?? undefined}>
            <PasswordInput id="del-password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Field id="del-confirm" label='Type "DELETE" to confirm'>
            <Input id="del-confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" />
          </Field>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)} disabled={pending}>
            Cancel
          </Button>
          <Button
            className="bg-destructive hover:bg-destructive/90 text-white"
            disabled={!password || confirm !== "DELETE" || pending}
            onClick={onDelete}
          >
            {pending && <Loader2 className="animate-spin" />}
            Delete permanently
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
