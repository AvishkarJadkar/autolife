/**
 * Only allow same-site relative paths, to prevent open redirects via ?next=.
 *
 * The value is resolved the way the browser will resolve it (which strips tabs and newlines, so
 * "/\t/evil.com" would become "//evil.com") and rejected unless it stays on this origin.
 */
export function safeNext(next: string | null | undefined, fallback = "/home"): string {
  if (!next || !next.startsWith("/") || /[\u0000-\u001f\\]/.test(next)) return fallback;
  const base = "https://autolife.invalid";
  let url: URL;
  try {
    url = new URL(next, base);
  } catch {
    return fallback;
  }
  if (url.origin !== base) return fallback;
  return `${url.pathname}${url.search}${url.hash}`;
}
