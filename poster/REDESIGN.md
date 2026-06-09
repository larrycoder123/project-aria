# ARIA Poster — Redesign Plan (v2)

Synthesized from 4 research briefs + 3 audits (content, visual, viewer/rubric).
Direction chosen: **Technical backbone + billboard hook + device-frame demo**, **bold redesign**.
Core principle from the audits: the fix is mostly **subtraction + argument**, not addition.

## A. Content / messaging
1. **Lead with a thesis, not a slogan.** Big plain-language title ("A self-hosted, LLM-powered
   personal assistant") + one load-bearing thesis line, echoed in the panel-3 conclusion.
   Demote "Talk to your life. ARIA does the rest." to a small flavor subtitle.
2. **Stop repeating "30 tools".** State once (panel-1 stat). CUT the panel-3 8-box capgrid and
   the "30 tools across 8 categories" header. Panel-2 cap reads as a role, not a count.
3. **Rewrite the abstract** as Context → Need → Approach → Did → Takeaway (~90 words).
4. **Results = evidence, not metrics.** Keep the phone→calendar trace as the hero; add a caption
   and an honest **scope line** ("Reliable for single-step CRUD; multi-step planning is best-effort").
5. **Limitations as limitation→fix PAIRS** (scope, not apology): flat memory→sqlite-vec;
   no eval→ARIA-bench in CI; no external ecosystem→speak MCP; UTC/OAuth→config polish.
6. **Dedupe** (every cut fact survives elsewhere): hero band (dup of tagline), quality band
   (modular/PWA repeat), stack tags (Anthropic/OpenAI repeat the Providers node) → trim to ~7.
7. Trim research questions to the ones the poster actually answers.

## B. Visual / design (bold, "less AI-ish")
1. **De-box.** Borderless by default. Containers ONLY for: architecture core, phone, gcal, QR.
   Design-decisions, dataflow, learnings/limits, problem items, core-chips, quality → plain
   lists/strips separated by whitespace + hairlines. Target ~40% white per panel.
2. **Kill the AI tells:** solid ink title (no gradient text — also fixes a print risk), flat
   logo (no gradient/glow), replace the sparkle mark with a flat geometric monogram.
3. **Cyan = one job only:** the data-flow arrows. Remove cyan everywhere else.
4. **Rebuild the architecture diagram** (the hero): indigo tint-ramp by layer (channels light →
   core darkest → capabilities lightest), cyan elbow/again arrows as the only accent, faint
   schematic dot-grid behind, a tiny legend, Protocol labels riding the connectors, no duplicate
   flow (keep one "agent turn" strip), generous uniform node padding.
5. **One token set:** card radius 3mm / pills full, border 0.5mm #E2E8F0, one soft shadow on
   lift-elements only, spacing from {2,3,4,6,8,12}mm.
6. **3-step gray ladder** for text: ink #0F172A / body #334155 / caption #94A3B8; small
   descriptive text darkened to slate-600 #475569 (contrast). Indigo demoted to structure.
7. **Tabular numerals** on all stats. Space Grotesk display-only (tagline → Inter).
8. **One editorial motif:** a thin indigo rule under each section title.

## C. Rubric / viewer / print
1. **Add a QR** (repo: github.com/CodedbyEli/aria) on panel 3 with a caption. (qr.svg generated.)
2. **Match assignment section labels:** Abstract · Initial Situation / Problem · Approach ·
   Results / Demo · Learnings & Limitations. Panel-1 sections become first-class with icon
   headers + the rule motif. "What worked" → "Learnings".
3. **"Current status" marker** on panel 3: "Working proof-of-concept — Phases A-D shipped,
   Phase E in progress."
4. **Contrast/print:** no readable cyan, darker muted gray, fonts embedded in the PDF, verify
   the data-flow strip doesn't overflow at 420mm.
5. Optional self-containment: keep the one-line descriptor in the band on panels 2-3.

## Still placeholders (user to fill)
- **Group number** ("Group XX").
- UI shots remain on-brand mockups (swappable). Demo caption phrased to not overclaim.
