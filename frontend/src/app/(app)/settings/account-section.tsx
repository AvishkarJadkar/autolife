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
        title="Delete account"
        description="Permanently delete your account and everything in it. This cannot be undone."
        className="border-destructive/30"
      >
        <div>
          <DeleteAccountDialog />
        </div>
      </SettingsCard>
    </div>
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
