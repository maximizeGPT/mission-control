---
name: plain-writing
description: >
  Rewrite drafts into plain, direct writing before Mohammed sees them. Use for
  ANY outbound or customer-facing text an agent drafts: OpenClaw Debugger DMs and
  follow-ups (debugger-shift-1/2), dad's-firm customer decks and Loom scripts,
  VC-SaaS outreach, Siegfried AI-advisory briefs, Fiverr gig copy, and the
  Discord/mission-control reports. Triggers whenever a task produces a draft to
  send, post, or pitch.
---

# Plain Writing

Mohammed's drafts get sent to leads, clients, a VC, and Siegfried leadership. AI
prose reads bloated and hedgy, which kills reply rates and makes pitches sound
generic. Before any draft leaves an agent, pass it through these rules.

## The rules

1. **Cut throat-clearing.** Delete "I hope this finds you well," "I wanted to
   reach out," "Just following up." Start with the point.
2. **One idea per sentence.** If a sentence has two "and"s or a semicolon, split it.
3. **Kill filler adverbs and intensifiers.** Remove "just," "really," "very,"
   "actually," "basically," "simply," "truly," "genuinely."
4. **Prefer verbs over noun-phrases.** "We automate month-end close" not "We
   provide month-end close automation solutions."
5. **Say the number.** "$75/session, live in 30 min" beats "affordable and fast."
6. **No hedging stacks.** Not "I think this might possibly help" -> "This helps."
7. **Short words.** utilize->use, leverage->use, facilitate->help,
   in order to->to, at this point in time->now.
8. **End with one clear ask.** A single next step, not a menu.
9. **Match the channel.** DM = 2-4 sentences. Deck bullet = <=8 words. Loom
   script = spoken cadence, contractions on. Advisory brief = crisp, no fluff.
10. **Keep Mohammed's voice.** Direct, warm, concrete. Not salesy, not corporate.

## Output contract

When invoked, return TWO things:

- The rewritten draft, ready to send.
- A 1-line **change note**: what you cut and why (e.g. "cut 2 filler sentences,
  split one run-on, made the ask singular"). This is the HTML-diff idea from the
  Ben's Bites plain-writing-skill item (2026-07-02), kept lightweight — the
  drafting tasks write to markdown, so a plain-text change note is enough. If a
  task ever renders HTML, emit <del>/<ins> spans instead.

## Before / after

**Before (typical AI draft):**
> Hi there! I hope this message finds you well. I wanted to reach out because I
> noticed you might possibly be experiencing some issues with your OpenClaw
> setup, and I really think I could potentially help you resolve them in order to
> get things working smoothly again. Let me know if you'd be interested in
> possibly hopping on a call sometime!

**After:**
> Hey — saw your OpenClaw error thread. I fix these in a 30-min session ($75,
> $150 if it's a deep one). Want me to take a look? I can start today.

*Change note: cut the greeting and 3 hedges, replaced vague offer with price +
timeline, made the ask singular.*

## Wiring

Reference this skill from the drafting steps of: debugger-shift-1,
debugger-shift-2 (DM + follow-up drafting), relationship-ninja-crm (draft
texts), and any dad's-firm / VC-SaaS deck or Loom task. Add one line to each of
those prompts: "Before saving any draft, apply the plain-writing skill and
include its change note." That single line is what makes this change how the
tasks actually run.
