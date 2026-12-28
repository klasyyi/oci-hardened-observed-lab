# Postmortem — <Short Incident Title>

> Template for Phase 4 (`docs/postmortem-example.md`). Document **one real misconfiguration or failure** encountered, debugged, and fixed while building the Hardened & Observed OCI Cloud Lab.

## Metadata
- **Date:** `YYYY-MM-DD`
- **Phase:** Phase 1 / 2 / 3 / 4
- **Component:** (e.g., NSG / Ansible firewall / Grafana Alloy / Instance Principal / Ampere A1)
- **Severity:** Low / Medium / High
- **Time to Detect:** `<duration>`
- **Time to Resolve:** `<duration>`

## Summary
One short paragraph describing what broke, why it mattered, and how it was resolved.

## Impact
- Which service/flow was affected? (User Traffic / Admin & IaC / Observability / Backups)
- Was any Always Free quota, security boundary, or availability impacted?

## Timeline (UTC+8)
- `HH:MM` — Change applied or fault triggered.
- `HH:MM` — Symptom/alert observed (include screenshot reference in `docs/screenshots/`).
- `HH:MM` — Root cause isolated (exact command/log snippet).
- `HH:MM` — Fix applied and verified.

## Root Cause
Explain the exact technical root cause (e.g., missing NSG egress rule, SELinux/firewalld block, wrong systemd unit name in Alloy config, IAM policy scoping error).

## Detection & Alerting
- Did Prometheus / Loki / Grafana catch it?
- If not, what alert rule or validator check should have caught it?

## Resolution
Exact Terraform/Ansible/config fix committed (link to file or diff summary).

## Action Items (Escalation Ladder)
- [ ] **Tier 1 (Code Check):** Check to add in `scripts/validate_infra.py` (if automatable)
- [ ] **Tier 2 (Example):** Example to add in `.agents/skills/oci-lab-builder/examples/good_iac_examples.md`
- [ ] **Tier 3 (Rule):** Concise rule to add in `AGENTS.md` or Fresh Reviewer checklist
