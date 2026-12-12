"use client";

import { LogOut, Monitor, Moon, Sun, UserRound, Shield, SlidersHorizontal } from "lucide-react";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
  CommandShortcut,
} from "@/components/ui/command";
import { useThemePreference } from "@/hooks/use-theme-preference";
import { useLogout } from "@/hooks/use-user";
import { ALL_NAV } from "./nav";

/** Every word typed must start a word in the item (cmdk's default fuzzy match is too loose). */
function wordPrefixFilter(value: string, search: string): number {
  const words = value.toLowerCase().split(/[\s&]+/).filter(Boolean);
  const terms = search.toLowerCase().trim().split(/\s+/).filter(Boolean);
  if (terms.length === 0) return 1;
  const all = terms.every((t) => words.some((w) => w.startsWith(t)));
  if (!all) return 0;
  return words[0]?.startsWith(terms[0]) ? 1 : 0.8;
}

type CommandMenuCtx = { open: () => void };
const Ctx = createContext<CommandMenuCtx>({ open: () => {} });
export const useCommandMenu = () => useContext(Ctx);

export function CommandMenuProvider({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const router = useRouter();
  const setThemePref = useThemePreference();
  const logout = useLogout();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const run = useCallback((fn: () => void) => {
    setOpen(false);
    fn();
  }, []);

  return (
    <Ctx.Provider value={{ open: () => setOpen(true) }}>
      {children}
      <CommandDialog open={open} onOpenChange={setOpen} title="Command menu" description="Jump to a page or run a command">
        <Command filter={wordPrefixFilter}>
          <CommandInput placeholder="Type a command or search…" />
          <CommandList>
            <CommandEmpty>No results.</CommandEmpty>
            <CommandGroup heading="Go to">
              {ALL_NAV.map((item) => (
                <CommandItem
                  key={item.href}
                  value={`${item.label} ${item.keywords?.join(" ") ?? ""}`}
                  onSelect={() => run(() => router.push(item.href))}
                >
                  <item.icon />
                  {item.label}
                  {!item.available && <CommandShortcut>Soon</CommandShortcut>}
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandSeparator />
            <CommandGroup heading="Settings">
              <CommandItem value="edit profile name timezone" onSelect={() => run(() => router.push("/settings?tab=profile"))}>
                <UserRound />
                Edit profile
              </CommandItem>
              <CommandItem value="preferences notifications clock week" onSelect={() => run(() => router.push("/settings?tab=preferences"))}>
                <SlidersHorizontal />
                Preferences
              </CommandItem>
              <CommandItem value="security password sessions" onSelect={() => run(() => router.push("/settings?tab=security"))}>
                <Shield />
                Security &amp; sessions
              </CommandItem>
            </CommandGroup>
            <CommandSeparator />
            <CommandGroup heading="Appearance">
              <CommandItem value="theme light" onSelect={() => run(() => setThemePref("light"))}>
                <Sun />
                Light theme
              </CommandItem>
              <CommandItem value="theme dark" onSelect={() => run(() => setThemePref("dark"))}>
                <Moon />
                Dark theme
              </CommandItem>
              <CommandItem value="theme system" onSelect={() => run(() => setThemePref("system"))}>
                <Monitor />
                Match system theme
              </CommandItem>
            </CommandGroup>
            <CommandSeparator />
            <CommandGroup heading="Account">
              <CommandItem value="sign out log out" onSelect={() => run(() => logout.mutate())}>
                <LogOut />
                Sign out
              </CommandItem>
            </CommandGroup>
          </CommandList>
        </Command>
      </CommandDialog>
    </Ctx.Provider>
  );
}
