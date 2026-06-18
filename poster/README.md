# ARIA Poster

A 3-panel project poster for the TU Wien *Generative AI and LLM Based Systems* poster
session. Three **A3 landscape** pages (420 × 297 mm), stacked vertically into one tall
poster, built as a single HTML file and exported to a 3-page PDF.

## Files

| File | Purpose |
|---|---|
| `poster.html` | The poster. One file, three `.page` sections, print CSS. Edit this. |
| `poster.pdf` | Exported deliverable (3 × A3 landscape). Regenerate after edits. |
| `CONTENT.md` | All poster copy with verified numbers. Single source of truth, edit first. |
| `PLAN.md` | Layout plan: design system, grid, per-page zones. |
| `ROADMAP.md` | Validated next-steps (feeds the "What's next" section + continued work). |
| `preview-*.png` | Page previews for quick review (regenerated). |

## Page narrative

1. **What & Why** — title, group, members, hero takeaway, abstract, problem, questions.
2. **How** — the approach, with the layered Protocol-based architecture as the centerpiece.
3. **Results & Next** — natural-language → action demo, capabilities, quality, learnings.

## Before printing

- Fill in the real **group number** (search `Group XX` in `poster.html`).
- The UI screenshots are on-brand vector mockups; swap in real captures if preferred.

## Regenerate the PDF + previews

Uses headless Chrome (reliable `@page` + background-graphics support) and Poppler.

```bash
cd poster
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless=new --disable-gpu --no-pdf-header-footer --virtual-time-budget=12000 \
  --print-to-pdf="poster.pdf" \
  "file://$PWD/poster.html"

pdftoppm -png -r 110 poster.pdf preview   # quick previews
```

Verify the result is **exactly 3 pages, A3 landscape** (`pdfinfo poster.pdf`).

## Manual export (browser)

Open `poster.html` → Print → **Save as PDF**, paper **A3**, orientation **Landscape**,
margins **None**, **Background graphics ON**.

## Port to Figma (optional)

The poster is plain HTML/CSS with design tokens (CSS variables) and inline SVG icons, so it
maps cleanly onto a Figma rebuild via the Figma MCP if richer design editing is wanted.
