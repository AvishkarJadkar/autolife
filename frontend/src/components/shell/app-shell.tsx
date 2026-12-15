"use client";

import { Menu, Search } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import { useEffect, useRef, useState } from "react";
import { FullPageLoader } from "@/components/common/full-page-loader";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { useLocalStorageFlag } from "@/hooks/use-local-storage";
import { useMe } from "@/hooks/use-user";
import { isUnauthenticated } from "@/lib/api";
import { cn } from "@/lib/utils";
import { CommandMenuProvider, useCommandMenu } from "./command-menu";
import { SidebarContent } from "./sidebar";
import { UserContext } from "./user-context";
import { NotificationBell } from "@/features/notifications/notification-bell";
import { useNotificationStream } from "@/features/notifications/use-notification-stream";

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const me = useMe();

  useEffect(() => {
    if (me.error && isUnauthenticated(me.error)) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (me.data && !me.data.onboarding_completed_at) {
      router.replace("/onboarding");
    }
  }, [me.error, me.data, router, pathname]);

  if (!me.data || !me.data.onboarding_completed_at) {
    const fatal = me.error && !isUnauthenticated(me.error) ? me.error : null;
    return <FullPageLoader error={fatal} onRetry={() => me.refetch()} />;
  }

  return (
    <UserContext.Provider value={me.data}>
      <ThemeSync theme={me.data.preferences.theme} />
      <NotificationStream enabled={me.data.preferences.notify_browser} />
      <CommandMenuProvider>
        <ShellLayout>{children}</ShellLayout>
      </CommandMenuProvider>
    </UserContext.Provider>
  );
}

function NotificationStream({ enabled }: { enabled: boolean }) {
  useNotificationStream(enabled);
  return null;
}

/** Applies the saved theme once per sign-in so it follows the user across devices. */
function ThemeSync({ theme }: { theme: string }) {
  const { setTheme } = useTheme();
  const applied = useRef(false);
  useEffect(() => {
    if (!applied.current) {
      setTheme(theme);
      applied.current = true;
    }
  }, [theme, setTheme]);
  return null;
}

function ShellLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useLocalStorageFlag("autolife.sidebar.collapsed");
  const [mobileOpen, setMobileOpen] = useState(false);
  const { open } = useCommandMenu();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "b" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setCollapsed(!collapsed);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [collapsed, setCollapsed]);

  return (
    <div className="bg-canvas flex min-h-svh">
      <a
        href="#main"
        className="bg-background sr-only z-50 rounded-md px-3 py-2 text-sm focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <aside
        className={cn(
          "bg-sidebar sticky top-0 hidden h-svh shrink-0 border-r transition-[width] duration-200 ease-out md:block",
          collapsed ? "w-[60px]" : "w-[244px]",
        )}
      >
        <SidebarContent collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} />
      </aside>

      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className="bg-sidebar w-[272px] p-0" showCloseButton={false}>
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SidebarContent onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col overflow-x-clip">
        <header className="bg-canvas/80 sticky top-0 z-20 flex h-12 items-center justify-between border-b px-3 backdrop-blur md:hidden">
          <Button variant="ghost" size="icon" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
            <Menu />
          </Button>
          <Logo />
          <div className="flex items-center">
            <NotificationBell align="end" />
            <Button variant="ghost" size="icon" onClick={open} aria-label="Search and commands">
              <Search />
            </Button>
          </div>
        </header>
        <main id="main" className="flex-1">
          {/* Each page fades up once as it arrives (keyed, so it replays on navigation). */}
          <div key={pathname} className="enter">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
