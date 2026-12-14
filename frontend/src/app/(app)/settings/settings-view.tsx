"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Page, PageHeader } from "@/components/common/page";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AccountSection } from "./account-section";
import { ActivitySection } from "./activity-section";
import { AIModelSection } from "./ai-model-section";
import { ConnectionsSection } from "./connections-section";
import { PermissionsSection } from "./permissions-section";
import { PreferencesSection } from "./preferences-section";
import { ProfileSection } from "./profile-section";
import { SecuritySection } from "./security-section";

const TABS = ["profile", "preferences", "ai", "permissions", "connections", "activity", "security", "account"] as const;
type Tab = (typeof TABS)[number];

export function SettingsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const raw = params.get("tab");
  const tab: Tab = TABS.includes(raw as Tab) ? (raw as Tab) : "profile";

  return (
    <Page className="max-w-3xl">
      <PageHeader title="Settings" description="Manage your profile, preferences, permissions, connected apps and account." />
      <Tabs value={tab} onValueChange={(v) => router.replace(`${pathname}?tab=${v}`, { scroll: false })}>
        <div className="-mx-1 mb-6 overflow-x-auto px-1 [scrollbar-width:none]">
        <TabsList className="w-max">
          <TabsTrigger value="profile">Profile</TabsTrigger>
          <TabsTrigger value="preferences">Preferences</TabsTrigger>
          <TabsTrigger value="ai">AI model</TabsTrigger>
          <TabsTrigger value="permissions">Permissions</TabsTrigger>
          <TabsTrigger value="connections">Connections</TabsTrigger>
          <TabsTrigger value="activity">Activity</TabsTrigger>
          <TabsTrigger value="security">Security</TabsTrigger>
          <TabsTrigger value="account">Account</TabsTrigger>
        </TabsList>
        </div>
        <TabsContent value="profile"><ProfileSection /></TabsContent>
        <TabsContent value="preferences"><PreferencesSection /></TabsContent>
        <TabsContent value="ai"><AIModelSection /></TabsContent>
        <TabsContent value="permissions"><PermissionsSection /></TabsContent>
        <TabsContent value="connections"><ConnectionsSection /></TabsContent>
        <TabsContent value="activity"><ActivitySection /></TabsContent>
        <TabsContent value="security"><SecuritySection /></TabsContent>
        <TabsContent value="account"><AccountSection /></TabsContent>
      </Tabs>
    </Page>
  );
}
