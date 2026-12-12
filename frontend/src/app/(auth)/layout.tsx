import Link from "next/link";
import { Logo } from "@/components/brand/logo";

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="bg-canvas relative flex min-h-svh flex-col">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-80 bg-[radial-gradient(60%_100%_at_50%_0%,color-mix(in_oklch,var(--brand)_10%,transparent),transparent)]"
      />
      <header className="relative px-6 py-5">
        <Link href="/" className="inline-flex">
          <Logo />
        </Link>
      </header>
      <main className="relative flex flex-1 items-start justify-center px-4 pt-[8vh] pb-16">
        <div className="w-full max-w-[380px]">{children}</div>
      </main>
      <footer className="text-muted-foreground relative px-6 py-5 text-center text-xs">
        Your data stays yours. Nothing is shared without your permission.
      </footer>
    </div>
  );
}
