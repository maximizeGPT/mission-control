#!/usr/bin/env python3
"""
ClawRouter v0 — cost-first model router for Mohlt's Mac mini stack.

Why this exists
---------------
Ben's Bites (2026-07-21 "Better design than Fable" + 2026-07-23 "Caught cheating")
covered a convergent theme: everyone is shipping a model *router* now — Cursor's
router (~60% lower cost), Ramp Router (~30% savings, OpenAI-compatible endpoint),
and Factory. They all expose the same "cost / balance / intelligence" trio.

Mohammed already pays ~$20 into five prefunded providers (Qwen, Moonshot/Kimi,
Deepseek, Minimax, plus OpenRouter/Tavily) and runs under a HARD $200/month API
cap — but has no router, so every call defaults to whatever model the caller
happens to name. This is the v0 of the seeded "ClawRouter" future project: one
OpenAI-compatible-shaped entrypoint that picks the cheapest capable model for the
task tier, tracks estimated spend against the $200 cap, and refuses to route once
the cap is hit.

Zero third-party deps (stdlib urllib only) so it runs on the 16GB Mac mini as-is.

Usage
-----
    export QWEN_API_KEY=... MOONSHOT_API_KEY=... DEEPSEEK_API_KEY=... MINIMAX_API_KEY=...
    # route by tier:
    python3 clawrouter.py --tier cost        "Summarise this changelog: ..."
    python3 clawrouter.py --tier balance     "Draft a follow-up DM to a warm lead ..."
    python3 clawrouter.py --tier intelligence "Design the month-end close automation for ..."
    # route by task category (maps to a tier automatically):
    python3 clawrouter.py --task frontend    "Build a Next.js dashboard widget for ..."
    python3 clawrouter.py --task accounting   "Reconcile these GL entries ..."
    # check spend against the cap:
    python3 clawrouter.py --spend

As a library
------------
    from clawrouter import route
    text, meta = route("Draft a cold DM", tier="balance")
    print(meta["provider"], meta["est_cost_usd"])
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

# --------------------------------------------------------------------------- #
# Provider registry.
# prices are USD per 1M tokens (input, output), from each provider's public
# pricing as of 2026-07. Update when pricing moves — these drive routing.
# All five endpoints below speak the OpenAI /chat/completions schema.
# --------------------------------------------------------------------------- #
PROVIDERS = {
    "deepseek": {
        "base": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "key_env": "DEEPSEEK_API_KEY",
        "price_in": 0.27, "price_out": 1.10,
        "good_at": {"cost", "general", "accounting", "reasoning"},
    },
    "qwen": {
        "base": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "key_env": "QWEN_API_KEY",
        "price_in": 0.40, "price_out": 1.20,
        "good_at": {"cost", "general", "frontend", "multilingual"},
    },
    "minimax": {
        "base": "https://api.minimax.chat/v1",
        "model": "minimax-m2",
        "key_env": "MINIMAX_API_KEY",
        "price_in": 0.30, "price_out": 1.20,
        "good_at": {"cost", "general", "long_context"},
    },
    "moonshot": {
        # Kimi K3 (Ben's Bites 2026-07-21): tops Arena frontend-coding leaderboard,
        # 1M context, weights opened 2026-07-27. Strong but token-heavy → reserve
        # for the "intelligence" tier / frontend + coding work.
        "base": "https://api.moonshot.ai/v1",
        "model": "kimi-k3",
        "key_env": "MOONSHOT_API_KEY",
        "price_in": 0.60, "price_out": 2.50,
        "good_at": {"intelligence", "frontend", "coding", "reasoning", "long_context"},
    },
    "openrouter": {
        # fallback / breadth — only used when nothing above matches the task.
        "base": "https://openrouter.ai/api/v1",
        "model": "deepseek/deepseek-chat",
        "key_env": "OPENROUTER_API_KEY",
        "price_in": 0.30, "price_out": 1.20,
        "good_at": {"cost", "balance", "intelligence", "general"},
    },
}

# task category -> tier. Lets callers say WHAT the job is; router picks the tier.
TASK_TIERS = {
    "summarize": "cost", "classify": "cost", "extract": "cost", "triage": "cost",
    "dm": "balance", "draft": "balance", "email": "balance", "followup": "balance",
    "general": "balance", "research": "balance",
    "accounting": "intelligence", "frontend": "intelligence", "coding": "intelligence",
    "close": "intelligence", "architecture": "intelligence", "deck": "intelligence",
}

# tier -> ordered provider preference (cheapest-capable first).
TIER_ROUTES = {
    "cost":         ["deepseek", "minimax", "qwen", "openrouter"],
    "balance":      ["qwen", "deepseek", "minimax", "openrouter"],
    "intelligence": ["moonshot", "qwen", "deepseek", "openrouter"],
}

MONTHLY_CAP_USD = 200.0
SPEND_LOG = Path(__file__).with_name("clawrouter-spend.jsonl")


# --------------------------------------------------------------------------- #
# Spend tracking against the hard $200/month cap.
# --------------------------------------------------------------------------- #
def _month_key(ts: float | None = None) -> str:
    d = datetime.fromtimestamp(ts or time.time(), tz=timezone.utc)
    return d.strftime("%Y-%m")


def month_spend(month: str | None = None) -> float:
    month = month or _month_key()
    total = 0.0
    if SPEND_LOG.exists():
        for line in SPEND_LOG.read_text().splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("month") == month:
                total += rec.get("est_cost_usd", 0.0)
    return round(total, 4)


def _log_spend(provider: str, model: str, cost: float, tokens_in: int, tokens_out: int) -> None:
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "month": _month_key(),
        "provider": provider, "model": model,
        "tokens_in": tokens_in, "tokens_out": tokens_out,
        "est_cost_usd": round(cost, 6),
    }
    with SPEND_LOG.open("a") as f:
        f.write(json.dumps(rec) + "\n")


# --------------------------------------------------------------------------- #
# Routing.
# --------------------------------------------------------------------------- #
def pick_provider(tier: str, task: str | None = None) -> str:
    """Return the cheapest configured provider capable of the tier/task."""
    if task:
        tier = TASK_TIERS.get(task, tier)
    order = TIER_ROUTES.get(tier, TIER_ROUTES["balance"])
    for name in order:
        prov = PROVIDERS[name]
        if os.environ.get(prov["key_env"]):
            if task and task not in prov["good_at"] and tier not in prov["good_at"]:
                continue
            return name
    # relax the good_at filter if nothing matched but a key exists
    for name in order:
        if os.environ.get(PROVIDERS[name]["key_env"]):
            return name
    raise RuntimeError(
        "No provider API key found. Set one of: "
        + ", ".join(p["key_env"] for p in PROVIDERS.values())
    )


def _estimate_cost(prov: dict, tokens_in: int, tokens_out: int) -> float:
    return (tokens_in / 1e6) * prov["price_in"] + (tokens_out / 1e6) * prov["price_out"]


def route(prompt: str, tier: str = "balance", task: str | None = None,
          max_tokens: int = 1024, dry_run: bool = False) -> tuple[str, dict]:
    """
    Route a single prompt to the cheapest capable provider and return
    (response_text, metadata). Enforces the monthly cap before spending.
    """
    spent = month_spend()
    if spent >= MONTHLY_CAP_USD:
        raise RuntimeError(
            f"Monthly API cap hit: ${spent:.2f} / ${MONTHLY_CAP_USD:.0f} this month. "
            "ClawRouter is refusing new calls. Raise the cap or wait for month rollover."
        )

    name = pick_provider(tier, task)
    prov = PROVIDERS[name]
    est_in = max(1, len(prompt) // 4)  # ~4 chars/token heuristic
    est_cost = _estimate_cost(prov, est_in, max_tokens)

    meta = {
        "provider": name, "model": prov["model"], "tier": task and TASK_TIERS.get(task, tier) or tier,
        "task": task, "est_cost_usd": round(est_cost, 6),
        "month_spend_before": spent, "cap": MONTHLY_CAP_USD,
    }
    if dry_run:
        meta["dry_run"] = True
        return "", meta

    body = json.dumps({
        "model": prov["model"],
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
    }).encode()
    req = urllib.request.Request(
        prov["base"].rstrip("/") + "/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {os.environ[prov['key_env']]}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{name} HTTP {e.code}: {e.read().decode()[:300]}") from e

    text = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    t_in = usage.get("prompt_tokens", est_in)
    t_out = usage.get("completion_tokens", len(text) // 4)
    actual_cost = _estimate_cost(prov, t_in, t_out)
    _log_spend(name, prov["model"], actual_cost, t_in, t_out)

    meta.update({"est_cost_usd": round(actual_cost, 6),
                 "tokens_in": t_in, "tokens_out": t_out,
                 "month_spend_after": round(spent + actual_cost, 4)})
    return text, meta


# --------------------------------------------------------------------------- #
# CLI.
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ClawRouter v0 — cheapest-capable model router")
    ap.add_argument("prompt", nargs="?", help="prompt text")
    ap.add_argument("--tier", choices=list(TIER_ROUTES), default="balance")
    ap.add_argument("--task", choices=list(TASK_TIERS), help="task category (overrides --tier)")
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--dry-run", action="store_true", help="show routing decision, don't call")
    ap.add_argument("--spend", action="store_true", help="print this month's estimated spend and exit")
    args = ap.parse_args(argv)

    if args.spend:
        s = month_spend()
        pct = 100 * s / MONTHLY_CAP_USD
        print(f"{_month_key()}: ${s:.2f} / ${MONTHLY_CAP_USD:.0f}  ({pct:.1f}% of cap)")
        return 0

    if not args.prompt:
        ap.error("prompt required (or use --spend)")

    text, meta = route(args.prompt, tier=args.tier, task=args.task,
                        max_tokens=args.max_tokens, dry_run=args.dry_run)
    print(json.dumps(meta, indent=2), file=sys.stderr)
    if not args.dry_run:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
