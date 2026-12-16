import Link from "next/link";
import { Logo } from "@/components/brand/logo";

/** Public pages (privacy policy, terms): readable without an account. */
export default function LegalLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="bg-canvas min-h-svh">
      <header className="border-hairline border-b">
        <div className="mx-auto flex h-14 w-full max-w-3xl items-center justify-between px-5 sm:px-8">
          <Link href="/" aria-label="Autolife home" className="rounded-md">
            <Logo />
          </Link>
          <Link href="/login" className="text-muted-foreground hover:text-foreground text-sm transition-colors">
            Sign in
          </Link>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-3xl px-5 py-12 sm:px-8 sm:py-16">
        {children}
      </main>
      <footer className="border-hairline border-t">
        <nav
          aria-label="Legal"
          className="text-muted-foreground mx-auto flex w-full max-w-3xl flex-wrap gap-6 px-5 py-8 text-sm sm:px-8"
        >
          <Link href="/" className="hover:text-foreground transition-colors">
            Home
          </Link>
          <Link href="/privacy" className="hover:text-foreground transition-colors">
            Privacy Policy
          </Link>
          <Link href="/terms" className="hover:text-foreground transition-colors">
            Terms of Service
          </Link>
          <a href="mailto:privacy@autolifeos.in" className="hover:text-foreground transition-colors">
            privacy@autolifeos.in
          </a>
        </nav>
      </footer>
    </div>
  );
}
