"use client";

import { Moon, Sun } from "lucide-react";
import Link from "next/link";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";
import { Logo } from "@/components/brand/logo";
import { cn } from "@/lib/utils";

/** Fixed bar: clear over the hero, paper with a rule once the page scrolls. */
export function LandingHeader() {
  const [scrolled, setScrolled] = useState(false);
  const { resolvedTheme, setTheme } = useTheme();

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header className={cn("landing-nav text-foreground", scrolled && "is-scrolled")}>
      <div className="mx-auto grid h-full w-full max-w-6xl grid-cols-[1fr_auto] items-center gap-6 px-5 sm:px-8 md:grid-cols-[1fr_auto_1fr]">
        <Link href="/" aria-label="Autolife home" className="justify-self-start rounded-md">
          <Logo />
        </Link>
        <nav aria-label="Sections" className="hidden items-center gap-9 text-sm md:flex">
          <a href="#features" className="nav-link">
            Features
          </a>
          <a href="#how-it-works" className="nav-link">
            How it works
          </a>
          <a href="#privacy" className="nav-link">
            Privacy
          </a>
        </nav>
        <div className="flex items-center justify-self-end gap-5 text-sm">
          {/* Both icons render; CSS shows the one for the theme you'd switch to, so server and client agree. */}
          <button
            type="button"
            className="theme-toggle"
            aria-label="Switch between light and dark theme"
            onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
          >
            <Sun aria-hidden className="hidden size-[18px] dark:block" />
            <Moon aria-hidden className="size-[18px] dark:hidden" />
          </button>
          <Link href="/login" className="nav-link">
            Sign in
          </Link>
          <Link href="/signup" className="pill pill--sm hidden sm:inline-flex">
            Get started
          </Link>
        </div>
      </div>
    </header>
  );
}
