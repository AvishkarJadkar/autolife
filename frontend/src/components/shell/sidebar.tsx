"use client";

import { PanelLeftClose, PanelLeftOpen, Search } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "@/components/brand/logo";
import { Kbd } from "@/components/common/kbd";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { useCommandMenu } from "./command-menu";
import { PRIMARY_NAV, SETTINGS_NAV, type NavItem } from "./nav";
import { UserMenu } from "./user-menu";
import { NotificationBell } from "@/features/notifications/notification-bell";

export function SidebarContent({
  collapsed = false,
  onToggle,
  onNavigate,
}: {
  collapsed?: boolean;
  onToggle?: () => void;
  onNavigate?: () => void;
}) {
  const { open } = useCommandMenu();
  return (
    <div className="flex h-full flex-col gap-2 p-2">
      <div
        className={cn(
          "flex h-10 items-center px-1.5",
          collapsed ? "justify-center" : "justify-between",
        )}
      >
        {!collapsed && (
          <Link href="/home" onClick={onNavigate} aria-label="Autolife home">
            <Logo />
          </Link>
        )}
        <div
          className={cn("flex items-center gap-0.5", collapsed && "flex-col")}
        >
          {!collapsed && <NotificationBell />}
          {onToggle && (
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={onToggle}
                  aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                >
                  {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">
                {collapsed ? "Expand" : "Collapse"}{" "}
                <Kbd className="ml-1">Ctrl</Kbd> <Kbd>B</Kbd>
              </TooltipContent>
            </Tooltip>
          )}
        </div>
      </div>
      {collapsed && (
        <div className="flex justify-center">
          <NotificationBell side="right" />
        </div>
      )}

      <button
        type="button"
        onClick={() => {
          onNavigate?.();
          open();
        }}
        aria-label={collapsed ? "Search and commands" : undefined}
        aria-keyshortcuts="Control+K Meta+K"
        className={cn(
          "text-muted-foreground hover:text-foreground bg-background hover:bg-muted/60 flex h-8 items-center gap-2 rounded-lg border px-2 text-sm transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
          collapsed && "justify-center px-0",
        )}
      >
        <Search className="size-4" />
        {!collapsed && (
          <>
            <span className="flex-1 text-left">Search…</span>
            <Kbd>Ctrl K</Kbd>
          </>
        )}
      </button>

      <nav
        aria-label="Main"
        className="mt-2 flex flex-1 flex-col gap-0.5 overflow-y-auto"
      >
        {PRIMARY_NAV.map((item) => (
          <SidebarLink
            key={item.href}
            item={item}
            collapsed={collapsed}
            onNavigate={onNavigate}
          />
        ))}
      </nav>

      <div className="flex flex-col gap-0.5 border-t pt-2">
        <SidebarLink
          item={SETTINGS_NAV}
          collapsed={collapsed}
          onNavigate={onNavigate}
        />
        <UserMenu collapsed={collapsed} />
      </div>
    </div>
  );
}

function SidebarLink({
  item,
  collapsed,
  onNavigate,
}: {
  item: NavItem;
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
  const link = (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        "group relative flex h-8 items-center gap-2.5 rounded-lg px-2 text-sm transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-ring",
        active
          ? "bg-sidebar-accent text-sidebar-accent-foreground font-medium before:bg-brand before:absolute before:inset-y-2 before:-left-2 before:w-0.5 before:rounded-full"
          : "text-muted-foreground hover:bg-sidebar-accent/70 hover:text-foreground",
        collapsed && "justify-center px-0",
      )}
    >
      <item.icon
        className={cn("size-4 shrink-0", active && "text-brand")}
      />
      {!collapsed && (
        <>
          <span className="flex-1 truncate">{item.label}</span>
          {!item.available && (
            <span className="text-muted-foreground/80 text-xs">
              Soon
            </span>
          )}
        </>
      )}
    </Link>
  );
  if (!collapsed) return link;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{link}</TooltipTrigger>
      <TooltipContent side="right">{item.label}</TooltipContent>
    </Tooltip>
  );
}
