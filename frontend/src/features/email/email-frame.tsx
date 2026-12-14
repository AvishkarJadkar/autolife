"use client";

import { ImageOff, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const ALWAYS_KEY = "autolife.email.remoteImages";
const REMOTE =
  /\b(?:src|background)\s*=\s*["']?\s*(?:https?:)?\/\/|url\(\s*["']?\s*(?:https?:)?\/\//i;

/**
 * Renders an email's HTML the way mail apps do, safely:
 * - sandboxed iframe WITHOUT allow-scripts, so nothing in the email can run;
 * - a Content-Security-Policy that blocks scripts, forms, frames and (until the user allows it)
 *   remote images and styles, which senders use to track opens;
 * - same origin (no scripts can use it) only so this component can size the frame to its content.
 * The server has already stripped active content as well (sanitize_html).
 */
export function EmailFrame({ html }: { html: string }) {
  const [showImages, setShowImages] = useState(false);
  const [always, setAlways] = useState(false);
  const ref = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(120);
  const hasRemote = useMemo(() => REMOTE.test(html), [html]);

  useEffect(() => {
    // Read the saved preference after mount (localStorage isn't available on the server).
    queueMicrotask(() => setAlways(localStorage.getItem(ALWAYS_KEY) === "1"));
  }, []);
  const allowRemote = showImages || always;
  const { resolvedTheme } = useTheme();
  const [original, setOriginal] = useState(false);
  // Emails are designed for white backgrounds. In dark mode we invert the email's colours (and
  // invert images back), which is how most mail apps do a dark reading view.
  const dark = resolvedTheme === "dark" && !original;

  const doc = useMemo(() => {
    const remote = allowRemote ? " https: http:" : "";
    const csp = [
      "default-src 'none'",
      `img-src 'self' data: blob:${remote}`,
      `style-src 'unsafe-inline'${remote}`,
      `font-src data:${remote}`,
    ].join("; ");
    return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${csp}">
<base target="_blank">
<style>
  html { overflow-y: hidden; }
  html, body { margin: 0; background: ${dark ? "#f1f1f2" : "#fff"}; color: #1f2328; }
  ${
    dark
      ? `html { filter: invert(1) hue-rotate(180deg); }
  img, video, picture, svg, [background], [style*="background-image"] { filter: invert(1) hue-rotate(180deg); }`
      : ""
  }
  body { padding: 16px; font: 14px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
         overflow-wrap: anywhere; word-break: break-word; overflow-x: auto; }
  img { max-width: 100%; height: auto; }
  pre { white-space: pre-wrap; }
  a { color: #0b57d0; }
</style></head><body>${html}</body></html>`;
  }, [html, allowRemote, dark]);

  const measure = useCallback(() => {
    const d = ref.current?.contentDocument;
    if (!d?.documentElement) return;
    const content = Math.max(
      d.documentElement.scrollHeight,
      d.body?.scrollHeight ?? 0,
    );
    // +2 for the frame's own border (box-sizing: border-box), so no inner scrollbar appears.
    setHeight(Math.max(60, Math.ceil(content) + 2));
  }, []);

  const observer = useRef<ResizeObserver | null>(null);
  const onLoad = useCallback(() => {
    measure();
    observer.current?.disconnect();
    const doc = ref.current?.contentDocument;
    if (doc) {
      // Links open in a new tab; without noopener that page could navigate this frame to a fake
      // sign-in page ("reverse tabnabbing"). Set it on every link, and again just before a click.
      const harden = (a: Element) => a.setAttribute("rel", "noopener noreferrer");
      doc.querySelectorAll("a[href], area[href]").forEach(harden);
      doc.addEventListener(
        "click",
        (e) => {
          const link = (e.target as Element | null)?.closest?.("a[href], area[href]");
          if (link) harden(link);
        },
        true,
      );
    }
    const body = doc?.body;
    if (body) {
      // Re-measure as images load or the layout settles.
      observer.current = new ResizeObserver(measure);
      observer.current.observe(body);
    }
  }, [measure]);
  useEffect(() => () => observer.current?.disconnect(), []);

  return (
    <div className="grid gap-2">
      {(hasRemote && !allowRemote) || resolvedTheme === "dark" ? (
        <div className="text-muted-foreground flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
          {hasRemote && !allowRemote && (
            <>
              <span className="flex items-center gap-1.5">
                <ImageOff className="size-3.5" /> Images from the sender are
                hidden to protect your privacy.
              </span>
              <Button
                variant="link"
                size="sm"
                className="h-auto p-0 text-xs"
                onClick={() => setShowImages(true)}
              >
                Show images
              </Button>
              <Button
                variant="link"
                size="sm"
                className="h-auto p-0 text-xs"
                onClick={() => {
                  localStorage.setItem(ALWAYS_KEY, "1");
                  setAlways(true);
                }}
              >
                Always show
              </Button>
            </>
          )}
          {resolvedTheme === "dark" && (
            <Button
              variant="link"
              size="sm"
              className="text-muted-foreground ml-auto h-auto gap-1 p-0 text-xs"
              onClick={() => setOriginal((o) => !o)}
            >
              {original ? (
                <Moon className="size-3.5" />
              ) : (
                <Sun className="size-3.5" />
              )}
              {original ? "Dark view" : "Original colours"}
            </Button>
          )}
        </div>
      ) : null}
      <iframe
        ref={ref}
        title="Email content"
        srcDoc={doc}
        onLoad={onLoad}
        sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox"
        referrerPolicy="no-referrer"
        className={cn(
          "w-full rounded-md border",
          dark ? "bg-[#0e0e0d]" : "bg-white",
        )}
        style={{ height }}
      />
    </div>
  );
}
