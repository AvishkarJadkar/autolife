# Visual redesign plan — app + landing page

Branch: `feature/stage6-polish` → new branch `feature/visual-redesign`.
Scope: frontend only (`frontend/src`). No API, data or behaviour changes.

## 0. Sources and status

| Source | What it is | How it is used here |
|---|---|---|
| [nutlope/hallmark](https://github.com/nutlope/hallmark) | A design skill: a hard "Floor" of anti-default rules plus layout, type, colour and copy guidance. | Applied by hand (its Node scripts are not run). Landing = full redesign; app = restyle. Rules followed: no eyebrows, no tracked caps labels, no decorative dots or middle-dot meta, no hand-drawn OS window, no `transition: all`, `overflow-x: clip` on html/body, shrinkable grid tracks, hero fits 1280x800, no invented figures. Stamp at the top of `globals.css`. |
| [lucasmarkes/hairline](https://github.com/lucasmarkes/hairline) | `@lucasmarkes/hairline`: zero-dependency isometric line figures that answer the pointer. | Installed. `components/brand/line-figure.tsx` themes them with our tokens. Used once on the landing page (Settle) and in four first-run empty states (Drawer, Basket, Plot). |
| [meta/astryx](https://github.com/meta/astryx) | Meta's StyleX design system (150+ components). | Not adopted: it would replace every shadcn/Radix component. Its design specs (shape relationships, elevation, motion, agentic states) inform the token and assistant decisions. |
| 21st, unslop | Plugins in the Anthropic directory. | Optional; nothing depends on them. |

### Done (branch `feature/visual-redesign`)
- Phase A: warm paper/ink tokens (light + dark), slate-teal accent (hue 200), `--hairline`, `shadow-float`, chart palette, Newsreader display face, hairline cards, sentence-case labels, display-face page headers and wordmark.
- Phase B (partial): sidebar active tick in the accent.
- Phase C: Home rebuilt. Greeting and ask bar first, the briefing as a serif paragraph, then two columns: a schedule timeline with a current-time line plus priority tasks (left), reminders, habits and goals (right), all as hairline-topped sections instead of bordered cards.
- Fixes found by the full e2e run: inactive tab labels and past timeline events now meet contrast.
- Phase E: landing page rebuilt (hero + built assistant panel, "Ask in plain words", modules with the Settle figure, Ask/Review/Done, privacy, inverted closing band).
- Verified: typecheck, lint, production build, the full Playwright suite (32 tests), axe on `/`, `/login`, `/signup` in both themes, 375px and 1280px.

- Phase D: every module restyled.
  - Colour: all hard-coded Tailwind palette classes replaced with tokens (`success`, `warning`, new `warning-ink` for amber text, `destructive`, `brand`); calendar and habit colours moved onto the chart palette; priorities use tokens.
  - Assistant: dark user bubbles, hairline composer, serif start screen with a lined suggestion list, hairline tool chips, approval cards as receipts (warning edge while pending, no boxes inside boxes).
  - Tasks, Reminders: accent underline on the active view; Calendar: serif month title, hairline grid, accent for today and the now line.
  - Journal, Goals, Memory, Email, Automations, Settings, auth, onboarding: hairline surfaces instead of bordered cards, tinted wells instead of nested boxes, serif titles, accent for selected options; the auth page's background glow removed.
  - Copy: every middle-dot separator replaced with commas or words.
- Verified after Phase D: full Playwright suite (32 tests) and axe on every signed-in page in dark mode.

- Theme switched to Hallmark "Ribbon" (after owner feedback that the dark mode read brown and the landing felt generic):
  - Dark mode re-derived as Ribbon's "two in the morning" blue-black (hue 258) instead of the dimmed warm paper; light mode keeps Ribbon's "dawn" paper with a teal accent (hue 192).
  - Type: Instrument Sans for headings (replacing Newsreader), Figtree for text (replacing Geist).
  - Landing rebuilt on Ribbon's atmospheric hero: a canvas night where a far town's windows come on along the horizon and air drifts across the sky (paused off screen, still under reduced motion); a machined assistant panel that plays a scripted run (typing, tool steps, approval, approved) and loops; pill controls; sections fade up on scroll (CSS scroll timelines); a still night closing band.
  - The e2e `animationsDone` helper now skips scroll-driven animations, which never finish by design.

- Theme switched to Hallmark "Vantage" (steel) at the owner's request, replacing Ribbon:
  - Colour: dark is Vantage's blue-black (hue 235) with pale steel ink; lime (hue 126) is the one signal for primary, live and found. Light is derived: cool paper, ink primary buttons, the lime deepened for text and switches. Chart green moved to sea-green so lime never means "user colour".
  - Type: Geologica everywhere; headings at 300 to 350 with the sharpened-corner axis ("SHRP" 100); medium and semibold retuned to 440 and 520. Corner-tick frames (`.ticks`) and tabular figures with muted units (`.num`, `.u`).
  - Controls: pill buttons across the app; radius down to 6px.
  - Motion in the app: each page fades up once on arrival; lists, cards and Home panels arrive in a short stagger (`.stagger`).
  - Landing rebuilt, always dark: the hero is a point cloud of an example week (meetings as blocks, tasks due as towers, reminders as cones) that turns once every two minutes, with a sweep that lights it and turns the free time it finds lime, and leader callouts that follow their points. A second cloud is driven by working layer switches. Also the assistant demo, an activity log table, and one measured figure. Every figure is computed from the example week in `week-data.ts`.
  - Sign in, sign up and verify are always Vantage dark, continuing the landing.

- Follow-up: the landing follows the theme again, with a light/dark switch in its header (sign-in pages follow too). Light-mode primary buttons and selected chips are the deep green. The point cloud now resolves colour tokens through a canvas (Chrome reports oklch tokens as lab(), which the old parser missed) and re-reads them on a theme switch. New "Everything you run your life on" section (`context-flow.tsx`): sources connect and count up, their items travel as dots into the assistant, and lime dots from it fill the week's plan row by row; pausable, still under reduced motion.

### Still to do
- Stage 6 polish items outside the visual redesign (see the main plan).

## 1. Where the app is today

- Tokens: stock shadcn neutrals in `src/app/globals.css`, one indigo `--brand`, Geist Sans/Mono.
- Surfaces: `bg-card` + `ring-1 ring-foreground/10` cards (`ui/card.tsx`), `rounded-2xl border` on the landing page.
- Landing (`features/landing/landing.tsx`, 402 lines): centred hero + radial glow, 3-col feature card grid, 3 numbered steps, privacy list, CTA card. Clean, but it is the generic "SaaS template" layout the brief tells us to avoid: every section is a centred eyebrow/H2/paragraph over a card grid.
- App: consistent, but flat. Page headers are plain `text-2xl` (`common/page.tsx`), the dashboard is a stack of equal-weight cards, and nothing distinguishes the assistant (the product's centre) visually.

## 2. Design direction: "quiet paper, sharp ink"

One sentence: an editorial, calm interface where structure comes from hairlines and type, not boxes and colour.

**Type**
- Keep Geist Sans for UI. Add a display face for headings only (`--font-heading`), e.g. *Instrument Serif* or *Newsreader* via `next/font` (no new npm deps). Used on landing H1/H2, page titles, the dashboard greeting. Nowhere else.
- Tighten scale: 12 / 13 / 14 / 15 / 18 / 24 / 32 / 48 / 64. Tabular numerals for times, counts, streaks.

**Colour**
- Warm the neutrals slightly (hue ~80, chroma 0.003–0.006) for "paper"; keep dark mode cool-neutral.
- Keep one accent (`--brand`), used for: focus, the active nav item, the assistant, primary CTA. Everything else greyscale. Priority/status colours stay but desaturate ~15%.
- Real chart tokens (`--chart-1..5`) instead of five greys, so goals/habits progress reads at a glance.

**Lines and surfaces ("hairline")**
- New utilities in `globals.css`: `--hairline: color-mix(in oklch, var(--foreground) 9%, transparent)`, `.hairline` / `.hairline-b` / `.hairline-t` with 0.5px on 2x screens, 1px otherwise.
- Cards: drop ring + shadow in favour of a hairline and a 1-step background shift. Shadows only on things that float (popover, dialog, command menu, toasts) with one shared `--shadow-float`.
- Radius: 10px controls, 14px cards, 20px hero media. Remove `rounded-3xl`.

**Motion**
- One easing (`cubic-bezier(.2,.7,.2,1)`), two durations (150ms UI, 400ms entrance). Entrances only on first paint of a page, never on list re-renders. `prefers-reduced-motion` already handled.

## 3. Work, in order

### Phase A — Foundation (everything else depends on it)
1. `globals.css`: new neutral ramp, hairline tokens + utilities, shadow-float, chart palette, easing vars, heading font var. Light + dark.
2. `layout.tsx`: load display font, wire `--font-heading`; update `themeColor`.
3. `components/ui/*`: restyle `card`, `button` (crisper primary, quieter outline), `input`/`textarea` (hairline, focus ring in brand), `badge`, `tabs` (underline style), `dialog`/`sheet`/`popover`/`command` (shadow-float), `separator` (hairline).
4. `common/page.tsx`: `PageHeader` with display-font title, optional eyebrow/meta row, hairline under it.
5. `common/empty-state.tsx`: small line illustration slot + one-line copy + one action.
6. Check: `npm run typecheck`, `npm run lint`, `npm run test:e2e` (incl. `quality.spec.ts` axe contrast).

### Phase B — Shell
1. `shell/sidebar.tsx`: hairline right edge, grouped nav (Assistant on top as its own item with brand dot; Plan: Tasks/Calendar/Reminders; Life: Journal/Goals/Memory; System: Email/Automations/Settings), quieter hover, active state = brand left tick + foreground text.
2. `shell/command-menu.tsx`: larger, float shadow, section labels, keyboard hints right-aligned.
3. `shell/app-shell.tsx`: content area on `--canvas`, page surface on `--background`, consistent top bar on mobile.

### Phase C — Home dashboard (`app/(app)/home/home-dashboard.tsx`)
- Editorial header: display-font greeting, date + weather-free meta line, assistant input directly under it (the primary action).
- Two-column layout ≥lg: left = "Today" timeline (events + time-blocked tasks on one hairline rail), right = briefing, priority tasks, reminders, goal progress as compact lists — not equal-weight cards.
- Relevance ordering already exists in data; reflect it visually (top item larger, the rest list rows).

### Phase D — Modules (one PR-sized pass each, same primitives)
Assistant (message bubbles → hairline-separated turns, tool chips and approval cards restyled as "receipts"), Tasks, Calendar (gridlines as hairlines, event colours desaturated), Reminders, Email, Journal (reading width 68ch, display-font entry titles), Goals & Habits (chart tokens for streak heatmap/progress), Memory, Automations (run history as a vertical timeline), Settings, Auth + Onboarding.

### Phase E — Landing page redesign (`features/landing/*`)
Structure (replaces the centred-section template):
1. **Header**: logo left, 3 anchors, Sign in / Get started. Hairline appears on scroll only.
2. **Hero, left-aligned, 2 columns**: display-font H1 (≤8 words), one-sentence sub, two CTAs, "works without Google" note; right column = the existing `AssistantPreview`, restyled as a real app window (hairline chrome, approval card visible). No radial glow.
3. **Proof strip**: a single row of the real prompts ("Plan my day around my meetings" …) as a slow marquee, paused on hover and under reduced motion.
4. **"One system" bento**: asymmetric grid — Assistant (2×2, with a live-looking tool-call sequence), Calendar (week mini-grid), Tasks (3 rows), Email (approval card), Journal, Goals (progress ring), Memory. Each tile shows a tiny piece of real UI built from our own components, not an icon + paragraph.
5. **How it works**: Ask → Review → Done as a horizontal hairline timeline with the actual approval card in step 2.
6. **Privacy**: two-column, display-font statement left, 6 items right as a hairline-divided list (no icon tiles).
7. **Closing CTA**: full-width band on `--foreground` (inverted), display-font line, one button.
8. **Footer**: hairline top, logo, links, year.

Rules: every claim must match a shipped feature (CLAUDE.md §13.9 — no fake data/testimonials/logos/stats). Copy passes through **unslop**. Update `e2e/landing.spec.ts` for new structure.

### Phase F — Verify
- `typecheck`, `lint`, `test:e2e` (axe contrast in light + dark).
- Browser pass at 375 / 768 / 1280 / 1536, both themes, screenshots of landing + each module.
- Lighthouse on landing: no CLS from fonts (`display: swap` + size-adjust), LCP < 2.5s locally.

## 4. Risks
- Display serif can feel "lifestyle blog" if overused — headings only, never in UI controls.
- shadcn `ui/*` edits affect every screen: Phase A ships alone and gets a full e2e run before B starts.
- 21st components often bring framer-motion and other deps; CLAUDE.md §13.16 says no unnecessary deps, so we re-implement with Tailwind + `tw-animate-css`.

## 5. Estimate
A: ~0.5 day · B: ~0.5 · C: ~0.5 · D: ~2 · E: ~1 · F: ~0.5. Suggested commits: one per phase (D split per module).
