/** Shared typography for the public legal pages. */
export const LEGAL_UPDATED = "16 December 2026";
export const CONTACT_EMAIL = "privacy@autolifeos.in";

export function LegalTitle({ title, intro }: { title: string; intro: React.ReactNode }) {
  return (
    <div className="mb-10 grid gap-3">
      <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
      <p className="text-muted-foreground text-sm">Last updated {LEGAL_UPDATED}</p>
      <div className="text-muted-foreground leading-relaxed">{intro}</div>
    </div>
  );
}

export function LegalSection({ id, title, children }: { id?: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} className="mb-9 grid scroll-mt-6 gap-3 leading-relaxed">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="text-foreground/85 grid gap-3 [&_li]:ml-5 [&_li]:list-disc [&_li+li]:mt-1.5 [&_a]:underline [&_a]:underline-offset-2">
        {children}
      </div>
    </section>
  );
}
