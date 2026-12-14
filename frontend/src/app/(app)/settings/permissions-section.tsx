"use client";

import Link from "next/link";
import { toast } from "sonner";
import { SettingRow, SettingsCard } from "@/components/settings/section";
import { useCurrentUser } from "@/components/shell/user-context";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { usePermissions, useResetPermissions, useSetToolPermission } from "@/features/permissions/api";
import { useIntegrations } from "@/features/integrations/api";
import { useUpdatePreferences } from "@/hooks/use-user";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { PermissionMode, ToolPermission } from "@/types";

const MODE_LABEL: Record<PermissionMode, string> = { auto: "Automatic", ask: "Ask me", off: "Off" };
const MODE_HINT: Record<PermissionMode, string> = {
  auto: "Runs without asking. You can see it in the activity log.",
  ask: "Shows you an approval card first.",
  off: "Never used by the assistant or automations.",
};

export function PermissionsSection() {
  const permissions = usePermissions();
  const user = useCurrentUser();
  const updatePrefs = useUpdatePreferences();

  return (
    <div className="grid gap-6">
      <SettingsCard
        title="Default for changes"
        description="Applies to every action below that you haven't set yourself. Deleting data, changing existing events and sending email always ask first."
      >
        <SettingRow
          title="Assistant autonomy"
          description="How the assistant handles changes you can easily undo, like creating a task."
          htmlFor="perm-autonomy"
          control={
            <Select
              value={user.preferences.ai_autonomy}
              onValueChange={(v) =>
                updatePrefs.mutate(
                  { ai_autonomy: v as "ask" | "auto_reversible" },
                  {
                    onSuccess: () => {
                      toast.success("Default updated");
                      permissions.refetch();
                    },
                    onError: (e) => toast.error(errorMessage(e)),
                  },
                )
              }
            >
              <SelectTrigger id="perm-autonomy" className="w-56">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="ask">Ask before every change</SelectItem>
                <SelectItem value="auto_reversible">Make reversible changes freely</SelectItem>
              </SelectContent>
            </Select>
          }
        />
      </SettingsCard>

      {permissions.isPending ? (
        <Skeleton className="h-96 rounded-xl" />
      ) : permissions.isError ? (
        <SettingsCard title="Assistant actions">
          <div className="flex items-center justify-between gap-4">
            <p className="text-muted-foreground text-sm">{errorMessage(permissions.error, "Couldn't load permissions.")}</p>
            <Button variant="outline" size="sm" onClick={() => permissions.refetch()}>
              Try again
            </Button>
          </div>
        </SettingsCard>
      ) : (
        <ToolGroups groups={permissions.data.groups} tools={permissions.data.tools} />
      )}

      <ConnectedApps />
    </div>
  );
}

function ToolGroups({ groups, tools }: { groups: string[]; tools: ToolPermission[] }) {
  const reset = useResetPermissions();
  const customCount = tools.filter((t) => t.custom).length;
  const offCount = tools.filter((t) => t.mode === "off").length;
  const ordered = [...groups, ...new Set(tools.map((t) => t.group).filter((g) => !groups.includes(g)))];

  return (
    <SettingsCard
      title="Assistant actions"
      description="Choose what your assistant and automations may do. Turning an action off also withdraws any approvals still waiting for it."
      footer={
        <div className="flex w-full items-center justify-between gap-4">
          <span className="text-muted-foreground text-xs">
            {customCount === 0
              ? "Everything follows the defaults."
              : `${customCount} changed from the default${offCount ? `, ${offCount} turned off` : ""}.`}
          </span>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="outline" size="sm" disabled={customCount === 0 || reset.isPending}>
                Reset to defaults
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Reset all actions to their defaults?</AlertDialogTitle>
                <AlertDialogDescription>
                  Every action goes back to its default. Actions you turned off will be allowed again.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction
                  onClick={() =>
                    reset.mutate(undefined, {
                      onSuccess: () => toast.success("Permissions reset"),
                      onError: (e) => toast.error(errorMessage(e)),
                    })
                  }
                >
                  Reset
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      }
    >
      {ordered.map((group) => {
        const items = tools.filter((t) => t.group === group);
        if (items.length === 0) return null;
        return (
          <div key={group} className="grid gap-1">
            <h3 className="text-muted-foreground text-xs font-medium tracking-wide uppercase">{group}</h3>
            <ul className="divide-y">
              {items.map((t) => (
                <ToolRow key={t.name} tool={t} />
              ))}
            </ul>
          </div>
        );
      })}
    </SettingsCard>
  );
}

function ToolRow({ tool }: { tool: ToolPermission }) {
  const set = useSetToolPermission();
  const id = `perm-${tool.name}`;

  function change(value: string) {
    if (!value || value === tool.mode) return; // toggle groups emit "" when the active item is clicked
    const mode = value as PermissionMode;
    set.mutate(
      { name: tool.name, mode },
      {
        onSuccess: (res) => {
          const withdrawn = res.withdrawn ? ` ${res.withdrawn} waiting approval${res.withdrawn === 1 ? "" : "s"} withdrawn.` : "";
          toast.success(`${tool.label}: ${MODE_LABEL[mode]}.${withdrawn}`);
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    );
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3 first:pt-2 last:pb-0">
      <div className="grid min-w-0 flex-1 gap-0.5">
        <span id={id} className={cn("text-sm font-medium", tool.mode === "off" && "text-muted-foreground line-through")}>
          {tool.label}
          {tool.risk === "consequential" && (
            <Badge variant="outline" className="ml-2 align-middle text-[10px] font-normal">
              Always asks
            </Badge>
          )}
          {tool.custom && (
            <Badge variant="secondary" className="ml-2 align-middle text-[10px] font-normal">
              Changed
            </Badge>
          )}
        </span>
        <span className="text-muted-foreground text-xs">
          {tool.description}
          {tool.pending_approvals > 0 &&
            ` · ${tool.pending_approvals} waiting for your approval`}
        </span>
      </div>
      <ToggleGroup
        type="single"
        variant="outline"
        size="sm"
        spacing={0}
        value={tool.mode}
        onValueChange={change}
        disabled={set.isPending}
        aria-labelledby={id}
      >
        {tool.modes.map((m) => (
          <ToggleGroupItem
            key={m}
            value={m}
            title={MODE_HINT[m]}
            className={cn("px-3 text-xs", m === "off" && "data-[state=on]:text-destructive")}
          >
            {MODE_LABEL[m]}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </li>
  );
}

function ConnectedApps() {
  const integrations = useIntegrations();
  const google = integrations.data?.google;
  const account = google?.account;
  const names: Record<string, string> = { gmail: "Gmail", calendar: "Google Calendar" };
  let status = "Not connected.";
  if (google && !google.configured) status = "Not set up on this server.";
  else if (account?.status === "reauth_required") status = `Needs reconnecting (${account.email}).`;
  else if (account)
    status = `Connected as ${account.email}: ${account.features.map((f) => names[f] ?? f).join(" and ")}.`;

  return (
    <SettingsCard
      title="Connected apps"
      description="Access you've given Autolife to outside services. Disconnecting revokes it at the provider."
    >
      {integrations.isPending ? (
        <Skeleton className="h-10" />
      ) : integrations.isError ? (
        <p className="text-muted-foreground text-sm">Couldn&apos;t load connections.</p>
      ) : (
        <div className="flex items-center justify-between gap-6">
          <div className="grid gap-0.5">
            <span className="text-sm font-medium">Google</span>
            <span className="text-muted-foreground text-xs">{status}</span>
          </div>
          <Button variant="outline" size="sm" asChild>
            <Link href="/settings?tab=connections">{account ? "Manage" : "Open connections"}</Link>
          </Button>
        </div>
      )}
    </SettingsCard>
  );
}
