# Weekly Retrospective Log

Use this log to turn recurring mistakes into permanent guardrails.

## Escalation Ladder
When the same mistake happens **twice**, fix it at the highest reliable layer:
1. **Can a computer check it?** Add a deterministic check to `scripts/validate_infra.py`. Fix old code, then enable the check.
2. **Can an example show it?** Add one grounded BAD/GOOD example to `.agents/skills/oci-lab-builder/examples/good_iac_examples.md`.
3. **Otherwise:** Add one concise rule to `AGENTS.md` or the Fresh Reviewer rubric in `scripts/build_and_review.py`.

## Log

| Date | Phase / Component | Mistake Observed | Count | Escalation Tier (1/2/3) | Fix Implemented | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| _YYYY-MM-DD_ | _phase_2_ansible_ | _Example: attempted to flush OCI default iptables rules_ | 1 | 1 | _Blocked by `validate_infra.py` & `guard_oci_workspace.py`_ | Example |
