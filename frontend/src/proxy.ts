import { NextResponse, type NextRequest } from "next/server";

const SESSION_COOKIE = "autolife_session";

/**
 * Optimistic auth gate: send visitors without a session cookie to /login (except the landing
 * page at /).
 * The backend remains the authority — a stale cookie is caught client-side by a 401.
 */
export function proxy(request: NextRequest) {
  if (request.cookies.has(SESSION_COOKIE)) return NextResponse.next();
  // The landing page is public.
  if (request.nextUrl.pathname === "/") return NextResponse.next();
  const url = request.nextUrl.clone();
  const next = request.nextUrl.pathname + request.nextUrl.search;
  url.pathname = "/login";
  url.search = next && next !== "/" ? `?next=${encodeURIComponent(next)}` : "";
  return NextResponse.redirect(url);
}

export const config = {
  // Everything except auth pages, the public legal pages, the API proxy, Next internals and static files.
  matcher: ["/((?!login|signup|verify-email|privacy|terms|api|_next/static|_next/image|favicon.ico|.*\\.[\\w]+$).*)"],
};
