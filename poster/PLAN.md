# ARIA Poster — Layout Plan

3 × A3 **landscape** pages (420 × 297 mm), stacked vertically into one tall poster.
Built as one HTML file with three `.page` sections + print CSS, exported to a 3-page PDF.

## Design system (shared across all 3 pages)

- **Palette "Indigo Intelligence" on white** (light, modern-AI, clean)
  - Surface `#FFFFFF`, soft panel `#F8FAFC`, hairline `#E2E8F0`
  - Primary `#4F46E5`, primary-deep `#3730A3`, accent `#06B6D4` (used sparingly, one job)
  - Ink `#0F172A`, muted `#64748B`
- **Type:** Space Grotesk (headings, 700/800) + Inter (body, 400/500/600);
  JetBrains Mono for code/config snippets.
- **Grid:** 12 columns per page, 12 mm safe margin, 8 mm gutter, 8 px spacing rhythm.
- **Icons:** Lucide (inline SVG), one stroke weight, primary color.
- **Cohesion devices (repeat on every page):**
  - Slim top header band: ARIA wordmark (left) · course + group (center-right) · page "N / 3" (right).
  - Thin accent rule under the band. Footer line: repo · MIT · self-hosted.
  - No heavy boxes everywhere. Group with whitespace + soft `#F8FAFC` panels and hairlines only.
- **Anti-cliché rule:** avoid generic box-and-arrow soup. Diagram is intentional, labeled,
  uses depth/color hierarchy, not uniform rectangles with random connector lines.

---

## Page 1 — WHAT & WHY  (hook + framing)

Goal: in 3 seconds a viewer knows what ARIA is and why it matters.

| Zone | Cols | Content |
|---|---|---|
| Header band | 12 | wordmark · course/group · "1 / 3" |
| Title block | 12 | **ARIA** + expansion "Autonomous Reasoning and Intelligent Assistant"; members line: Group XX · Michael Bösch · Gabriel Natter · Elias Grabherr |
| Hero takeaway | 12 | One big line: "A self-hosted, LLM-powered personal manager you talk to in plain language, from any device." Set large, primary color, lots of whitespace. |
| Abstract | 7 | The short paragraph from CONTENT.md. |
| Stat chips | 5 | 4 chips: 30 tools · 3 channels · 2 LLM providers · 100% local. Visual teaser (capability, not vanity counts). |
| Problem | 6 | "Initial situation": 4 short pain-point items, each with a Lucide icon (fragmented apps, forms not words, cloud privacy, reactive-only). |
| Questions | 6 | "Questions we answer": the 4 numbered research questions, compact. |

Flow: title → hero → (abstract + chips) → (problem + questions). Top-down narrative.

---

## Page 2 — HOW  (approach, the visual centerpiece)

Goal: the architecture is the hero. This is the centerpiece per the brief.

| Zone | Cols | Content |
|---|---|---|
| Header band | 12 | "2 / 3" |
| Section title | 12 | "Approach — one agent core, everything else plugs in" |
| Architecture diagram | 8 | Layered diagram (custom HTML/SVG, not generic): top = Channels (terminal/Telegram/web) → middle = Agent core (loop + AgentEvent stream, state, prompt) → bottom = Providers / Tools / Storage / Connectors / Scheduler. The 4 Protocols shown as the seams between layers. Composition root (app.py) labeled as the wiring. Clean, depth via color tints + spacing, one accent path for the data flow. |
| Data-flow strip | 8 | Under the diagram: the one-line turn flow (User → run_turn → LLM → AgentEvent → tools → back → render). Horizontal, iconified. |
| Key design decisions | 4 | Right rail: 5 compact cards (Protocol + DI; tool errors as input; read-only scheduler; history compaction; env-only secrets). Icon + 1 line each. |
| Tech stack | 12 | Footer strip of small labeled chips: Python 3.13 · FastAPI+SSE · APScheduler · aiosqlite · prompt_toolkit · python-telegram-bot · Anthropic · OpenAI · ruff · mypy · pytest. |

Flow: title → big diagram (center) + design decisions (rail) → data flow → stack. Eye lands on diagram first.

---

## Page 3 — RESULTS & WHAT'S NEXT  (demo + learnings)

Goal: prove it's real and honest about status.

| Zone | Cols | Content |
|---|---|---|
| Header band | 12 | "3 / 3" |
| Section title | 12 | "Results & demo — natural language in, real action out" |
| Demo flow hero | 7 | Designed UI mockups (vector, on-brand, swappable for real screenshots): a phone Telegram-style chat showing "Add lunch with Anna next Monday 12:00" → ARIA confirms; an arrow → a Google Calendar event card. Shows NL → structured action. |
| Capabilities | 5 | "30 tools, 8 categories" as a tidy labeled grid with Lucide icons (tasks, notes, calendar, mail, memory, files, shell, google). |
| Quality band | 12 | Strip of meaningful signals (no vanity counts): Strict typing (mypy) · CI: ruff+mypy+pytest · Runs fully local · Modular by Protocol · MIT. |
| Learnings | 6 | "What worked": 3 wins (decoupled architecture, tool-errors-as-input, test ratio). Check-style icons. |
| Limitations / next | 6 | "What's next / honest limits": Phase E module system, UTC scheduler, Google OAuth setup, pin deps. Arrow/wrench icons. |
| Footer | 12 | repo link · MIT · "self-hosted, your data stays local". |

Flow: title → demo (proof) + capabilities → metrics → learnings + next. Honest close.

---

## Screenshots decision

Use **designed, on-brand UI mockups** (vector HTML/CSS) for the Telegram chat, the
NL→calendar flow, and optionally the web chat. Reasons: crisp in print, no API keys or
secrets needed, fully on-palette, and controllable alignment. They are built as swappable
blocks, so real screenshots can drop in later if wanted. (Decision per Michi's note to
pick what best fulfills the requirement.)

## Build & verify workflow

1. Build `poster.html` (one file, three `.page` sections) with the design system above.
2. Render/inspect with Playwright (Chromium) at A3 landscape; screenshot each page.
3. Iterate on alignment, hierarchy, whitespace against the brief checklist.
4. Export to PDF: A3 landscape, margins None, background graphics ON, exactly 3 pages.
5. Save `poster.pdf` + per-page PNGs in `/poster`.
