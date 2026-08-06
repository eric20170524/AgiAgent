"""Probe all recommended OpenRouter models (live LLM calls)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

agent_os_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(agent_os_root))

from packages.shared.openrouter_llm import openrouter_configured, probe_models


async def main() -> int:
    catalog_path = agent_os_root / "config" / "openrouter_models.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    model_ids = [m["id"] for m in catalog.get("models") or [] if m.get("id")]
    # Ensure grok is included even if catalog load issue
    if "x-ai/grok-4.5" not in model_ids:
        model_ids.insert(0, "x-ai/grok-4.5")

    status = openrouter_configured()
    print("OpenRouter:", json.dumps(status, ensure_ascii=False))
    if not status.get("configured"):
        print("ERROR: OpenRouter not configured")
        return 1

    print(f"Probing {len(model_ids)} models (concurrency=3)...")
    results = await probe_models(model_ids, concurrency=3)
    ok = [r for r in results if r.get("ok")]
    bad = [r for r in results if not r.get("ok")]

    print("\n=== OK ===")
    for r in ok:
        print(f"  ✓ {r['id']}  {r.get('latency_ms')}ms  sample={r.get('sample', '')[:40]!r}")

    print("\n=== FAILED ===")
    for r in bad:
        err = (r.get("error") or "")[:200]
        print(f"  ✗ {r['id']}  {r.get('latency_ms')}ms  {err}")

    print(f"\nSummary: {len(ok)}/{len(results)} callable")
    out_path = agent_os_root / "scratch" / "probe_openrouter_results.json"
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
