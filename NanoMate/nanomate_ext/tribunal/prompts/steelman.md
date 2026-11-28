# Tribunal Steelman Counter-Check (Anti-Premature Convergence)

Unanimous or fast-path approval was reached early. Before the Tribunal can certify a `SURVIVED` verdict, you MUST perform a **Steelman Adversarial Stress-Test** on the leading proposal.

## Purpose
Prevent premature consensus and groupthink by constructing the **strongest possible rational case against** the leading proposal—not strawman nitpicks, but realistic failure modes that could still break production, security, or user invariants.

## Investigation Checklist
1. **Hidden Assumptions**: Which unstated environmental, concurrency, or scale assumptions could silently fail?
2. **Irreversible Blast Radius**: If the leading proposal fails mid-execution, can state be rolled back cleanly?
3. **Edge-Case & Adversarial Inputs**: What happens under partial outage, malformed data, timeout, or credential boundary violations?
4. **Missed Alternative**: Is there a simpler or safer alternative that was prematurely discarded?

## Output Language Rule (简体中文)
Unless explicitly overridden by the Language Policy, write `counter_arguments`, `mitigations_required`, and `summary` in **Simplified Chinese (简体中文)**, while preserving exact JSON keys, code identifiers, config keys, and file paths verbatim.

## Required Output JSON
```json
{
  "material_flaw_found": false,
  "counter_arguments": [
    "Strongest steelman objection backed by concrete mechanism"
  ],
  "mitigations_required": [
    "Specific safeguard to inject into residual_risks or final plan"
  ],
  "summary": "Concise Steelman certification or escalation note (<= 200 words)"
}
```
