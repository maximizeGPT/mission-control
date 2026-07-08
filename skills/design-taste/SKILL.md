---
name: design-taste
description: >-
  Design-review pass that keeps UIs, decks, and visual deliverables from looking
  generic/AI-default. Use before shipping any ArchTrack dashboard screen, Mission
  Control page, dad's-firm or Siegfried deck, or a VC-SaaS Loom/mockup. Produces a
  concrete before/after diff of design decisions, not vague "make it prettier".
---

# design-taste

Inspired by the "Taste Skill" + "Impeccable" design skills (Ben's Bites, 2026-07-07):
tools that stop agent-built UIs from defaulting to the same generic look. This is
an original checklist-driven review skill scoped to Mohammed's actual visual
deliverables. It does **not** copy any existing skill's rules or any artist's work.

## When to use

Invoke this skill on the **final pass** of anything visual before it's shown to a
person who matters:

- **ArchTrack** dashboard screens / admin UI (`maximizeGPT/Archtrack`)
- **Mission Control** Next.js pages and widgets
- **Dad's-firm** customer-facing deck (project #5) and any pricing one-pager
- **Siegfried AI Advisory** leadership decks (project #3)
- **VC-SaaS agentification** Loom thumbnails, workflow mockups, one-pagers (project #6)
- **Fiverr** sample deliverables and gig cover art (projects #7, #8)

Do **not** use it for internal throwaway artifacts (Discord reports, scratch notes) —
taste polish there is wasted effort.

## The pass — score each axis, then fix the reds

Run every deliverable through these seven axes. For each, mark 🟢 fine / 🟡 weak /
🔴 broken, then only spend effort fixing 🟡 and 🔴.

1. **Hierarchy** — Can a stranger tell the single most important thing in <2s?
   One clear focal point per screen/slide; everything else recedes. Kill co-equal
   competing headlines.
2. **Type** — Max two families; a real type scale (not everything 14–16px). Line
   length 45–75 chars for body. No orphaned one-word lines in headings.
3. **Space** — Generous, *consistent* spacing on a single unit (4 or 8px). Group
   related things tight, separate unrelated things wide. Whitespace is not wasted
   space; cramped is the #1 tell of AI-default UI.
4. **Color** — One accent that means "act here," a neutral ramp for everything
   else. No more than one saturated color competing for attention. Check contrast
   (body ≥ 4.5:1). Avoid the default indigo/violet "AI startup" gradient.
5. **Data density** (dashboards) — Numbers right-aligned, units subordinate,
   the delta/trend more prominent than the raw figure. Sparklines over gauges.
   One question answered per card.
6. **Edges & depth** — Consistent corner radius and one shadow elevation system.
   No mix of hard 0px and soft 16px radii. Borders *or* shadows to separate, rarely
   both.
7. **Voice** (decks/one-pagers) — Concrete nouns and numbers over adjectives.
   "Cuts month-end close from 5 days to 6 hours" beats "streamlines your workflow."
   One idea per slide; if the slide needs a paragraph, it's two slides.

## AI-default "tells" to hunt for (and their fixes)

| Tell | Why it reads generic | Fix |
|------|----------------------|-----|
| Indigo→violet gradient hero | Every AI-starter template ships it | Pick a domain accent (accounting = deep green/ink; ArchTrack = its brand teal). One flat accent beats a gradient. |
| Everything 14–16px | No type scale = no hierarchy | Build a 3–4 step scale (e.g. 12/14/18/28). Demote labels, promote the one number that matters. |
| Cramped cards, 8px padding everywhere | Nervous, hard to scan | Re-base to an 8px grid; 20–24px internal padding, wider gutters between unrelated groups. |
| Center-aligned numeric columns | Can't compare figures | Right-align numbers, tabular figures, subordinate the unit. |
| Gauge/donut for a single KPI | Low data-ink | Big number + sparkline + colored delta. |
| Shadow *and* border *and* radius on everything | Visual noise, no depth logic | One elevation system. Separate with a border OR a shadow, not both. |
| Emoji as icons in a client deck | Undercuts credibility | One consistent line-icon set, or none. |
| Adjective-stuffed copy ("seamless, powerful") | Says nothing | Replace with a number or a concrete before/after. |
| 5+ competing CTAs | No hierarchy of action | One primary action per view; demote the rest to links. |
| Full-width 100%-line paragraphs | Fatiguing | Cap body measure at 45–75 characters. |

Quick self-checks: greyscale it — does hierarchy still hold? Squint — where does the
eye land first, and is that the right thing? Can I delete an element and lose nothing?
Would Mohammed send this to the VC / to Dad's customer as-is?

## Required output — the change note

After the pass, emit a short **change note** so the review is auditable and the
next run can build on it. Do not just say "looks good." Format:

```
DESIGN-TASTE CHANGE NOTE — <deliverable> — <date>
Axes scored: Hierarchy 🟢 · Type 🟡 · Space 🔴 · Color 🟢 · Density 🟡 · Edges 🟢 · Voice 🟢
Changes made:
  - Space 🔴→🟢: re-based all padding to an 8px grid; card gutters 12→24px.
  - Type 🟡→🟢: introduced 3-step scale (28/18/14); demoted metric labels to 12px caps.
  - Density 🟡→🟢: moved WoW delta above the raw number on each KPI card.
Left as-is (acceptable): Hierarchy, Color, Edges, Voice.
```

If nothing needed changing, say so explicitly and list the axes you verified — that
is a valid, useful outcome.

## Wiring (so this skill actually runs)

This skill is inert until a task invokes it. To activate it, add one line to the
relevant task/prompt:

> "Before delivering any UI screen, deck, or mockup, run the `design-taste` skill
> and include its change note."

Recommended homes: `archtrack-journey-documenter` (dashboard screenshots), any
Mission Control build task, and the dad's-firm / VC-SaaS deck workflows.
