# ARIA — Roadmap (post-poster, until end of term)

Validated against current (2025-2026) practice for LLM agent systems. Ordering is
deliberate: each milestone is independently demoable and de-risks the next. Sized for a
3-person team with ~4-8 weeks.

## Ranked milestones

1. **MCP client support** — *Effort M · plugs into Tool Protocol + `app.py`.*
   Add an adapter that connects to external Model Context Protocol servers and surfaces
   their tools behind ARIA's existing `Tool` Protocol. Highest leverage: instantly adds
   Notion / Linear / Slack / GitHub / filesystem tools with no per-service code, and puts
   ARIA on the dominant 2025-26 standard. MCP's tool shape ≈ ARIA's Tool shape, so it's a
   fit, not a rewrite. Do this *before* hand-writing more connectors.

2. **Local semantic memory (sqlite-vec)** — *Effort M · plugs into Store Protocol + prompt.*
   Add an embeddings column via sqlite-vec to the existing SQLite DB; expose a
   `semantic_search` tool and/or auto-retrieve relevant notes/memory into the prompt each
   turn (memory-block injection already exists). Most visible "intelligence" upgrade, and
   genuinely local-first, no external vector DB.

3. **ARIA-bench (tool-calling eval harness)** — *Effort M · agent loop + FakeProvider.*
   A small scripted benchmark measuring Tool Correctness and consistency (k-trial pass
   rate) across fixed personal-assistant scenarios, runnable in CI. Disproportionately
   valuable academically (a number + a graph + a method) and protects 1-2 from regressions.
   FakeProvider already gives you half a harness.

4. **Security hardening for the "lethal trifecta"** — *Effort S-M · permissions.py + tools.*
   ARIA mixes private data + untrusted content (incoming email) + external send
   (`send_email`), exactly OWASP's #1 LLM risk. Mark email/web content as untrusted and
   require explicit confirmation for outbound-write tools when a turn was influenced by it.

5. **Stretch: Phase E packaging OR expose ARIA as an MCP server** — *Effort S / M.*
   Either finish Phase E (CONTRIBUTING.md Protocol docs + one starter template +
   `.aria/modules/` discovery) or wrap ARIA's own tools as an MCP *server* so Claude
   Desktop / Cursor can drive it. Phase E is lower-risk; MCP-server is the flashier demo.

**Quick wins (hours, fold in opportunistically):** pin dependency versions; make the
scheduler timezone-configurable instead of UTC-only.

**Deliberately deprioritized:** multi-agent / sub-agents (ARIA's tasks aren't context-bound;
~15x token cost), voice/mobile (UX polish, low architectural novelty), more hand-written
connectors (MCP client makes most redundant).

## Sources
- MCP standard & 2026 roadmap: modelcontextprotocol.io, MCP Python SDK / FastMCP
- sqlite-vec local-first RAG: pingcap.com, dev.to/aairom
- Tool-calling eval dimensions: arXiv 2507.21504 (KDD 2025 survey), simmering.dev
- Prompt injection / lethal trifecta: OWASP GenAI LLM01, Palo Alto Unit 42
- When multi-agent is worth it: anthropic.com/engineering/multi-agent-research-system
