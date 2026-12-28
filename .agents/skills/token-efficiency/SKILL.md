---
name: token-efficiency
description: >-
  Lossless token-efficiency practices for this OCI Cloud Lab workspace. Keeps
  output quality identical or higher while cutting redundant cache_read_tokens
  and noisy tool output.
---

# Lossless Token Efficiency (OCI Cloud Lab)

Apply these habits whenever reading, editing, validating, or reviewing files in this repo:

1. **Do not re-read `AGENTS.md`.** It is already auto-injected into every turn as a workspace rule.
2. **Batch independent calls in one turn.** Issue all independent `read_file` calls together and all independent `write_file`/`edit_file` calls together to cut repeated `cache_read_tokens` prefixes.
3. **Read only the slice you need on large files.** Use `StartLine`/`EndLine` when inspecting a specific section of `terraform/network.tf`, `docs/ARCHITECTURE.md`, or logs.
4. **Edit surgically.** Use `edit_file` for targeted fixes instead of rewriting entire files.
5. **Compact noisy CLI output without losing signal.** Pipe verbose `terraform plan`, `ansible-playbook`, or log outputs through:
   ```powershell
   terraform plan -no-color | py scripts/compact_output.py --mode terraform
   ansible-playbook playbook.yml | py scripts/compact_output.py --mode ansible
   ```
   Use `--json --compact` on `scripts/validate_infra.py` for single-line Gate 1 JSON.
6. **Avoid redundant web searches.** Trust `docs/PROJECT_SPEC.md` and `docs/ARCHITECTURE.md` first; call `search_web` only for genuinely uncertain OCI/provider behavior.
7. **Never trade correctness for fewer tokens.** Never skip Gate 1/Gate 2 checks, never omit required specs/edge cases, and never weaken reviews.
