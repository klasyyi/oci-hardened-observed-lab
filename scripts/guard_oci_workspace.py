"""Antigravity PreToolUse hook enforcing OCI Cloud Lab workspace fences.

Contract (Antigravity hooks.json):
- Reads camelCase JSON from stdin.
- Emits strict camelCase JSON on stdout: {"decision": "allow"} or {"decision": "deny", "reason": "..."}.
- Always exits 0 (non-zero exits fail open in workspace hooks).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable

_PROTECTED_NAMES = ("project_spec.md", "spec.sha256")
_GUARDED_FLAGS = (
    "--update-hash",
    "--skip-hash",
    "--hash-file",
    "--spec-file",
)
_EXEMPT_SCAN_NAMES = ("validate_infra.py", "guard_oci_workspace.py")

_SECRET_BASENAMES = {
    "id_rsa",
    "id_ed25519",
    ".env",
    "terraform.tfvars",
    "terraform.tfvars.json",
}
_SECRET_EXTS = (".pem", ".key")

_PRIVKEY_RE = re.compile(r"-----BEGIN\s+[A-Z0-9 ]*PRIVATE KEY-----")
_DISCORD_WEBHOOK_RE = re.compile(
    r"https?://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]{20,}",
    re.IGNORECASE,
)
_TELEGRAM_TOKEN_RE = re.compile(
    r"https?://api\.telegram\.org/bot\d+:[A-Za-z0-9_-]{20,}",
    re.IGNORECASE,
)

_SHELL_WRITE_RE = re.compile(
    r"(?:"
    r"set-content|add-content|clear-content|out-file|new-item|set-item"
    r"|copy-item|move-item|rename-item|remove-item|xcopy|robocopy"
    r"|\b(?:cp|copy|cpi|mv|move|mi|ren|rni|ri|rm|del|erase|sc|ac|clc|si|ni|tee)\b"
    r"|\b(?:attrib|icacls|takeown)\b"
    r"|>>?"
    r"|shutil\."
    r"|os\.(?:replace|rename|remove|unlink|open|truncate)"
    r"|\.unlink\(|\.write_text\(|\.write_bytes\("
    r"|\[(?:system\.)?io\.file\]"
    r"|open\([^)]*['\"](?:[war+x]|r\+|rb\+|w\+|a\+)"
    r")",
    re.IGNORECASE,
)

_ENCODED_CMD_RE = re.compile(r"(?:^|\s)-(?:encodedcommand|enc|ec)\b", re.IGNORECASE)
_TF_DESTROY_RE = re.compile(r"\bterraform\s+destroy\b", re.IGNORECASE)
_TF_TARGET_RE = re.compile(r"(?:^|\s)-target(?:\s|=)", re.IGNORECASE)
_FIREWALL_FLUSH_RE = re.compile(
    r"(?:\biptables\s+(?:-F\b|--flush\b)|\bnft\s+flush\s+ruleset\b)",
    re.IGNORECASE,
)
_ADS_OR_DOT_RE = re.compile(r"(?::.*$|[.\s]+$)")


def _normalize_path(raw: str) -> str:
    return raw.replace("\\", "/").strip().lower()


def _clean_basename(raw_path: str) -> str:
    norm = _normalize_path(raw_path)
    name = Path(norm).name
    return _ADS_OR_DOT_RE.sub("", name).strip()


def _targets_protected_path(raw_path: str) -> bool:
    if not raw_path:
        return False
    if _clean_basename(raw_path) in _PROTECTED_NAMES:
        return True
    try:
        resolved = Path(raw_path).resolve(strict=False)
        if _clean_basename(str(resolved)) in _PROTECTED_NAMES:
            return True
    except Exception:
        pass
    norm = _normalize_path(raw_path)
    return any(norm.endswith("/" + p) for p in _PROTECTED_NAMES)


def _targets_secret_file(raw_path: str) -> bool:
    if not raw_path:
        return False
    base = _clean_basename(raw_path)
    if base in _SECRET_BASENAMES:
        return True
    if base.startswith(".env.") or base.startswith("id_rsa.") or base.startswith("id_ed25519."):
        return True
    if base.endswith(_SECRET_EXTS):
        return True
    return False


def _iter_written_texts(args: Dict[str, Any]) -> Iterable[str]:
    for key in ("Content", "content", "Replacement", "replacement"):
        val = args.get(key)
        if isinstance(val, str) and val:
            yield val
    edits = args.get("Edits") or args.get("edits")
    if isinstance(edits, list):
        for item in edits:
            if isinstance(item, dict):
                rep = item.get("Replacement") or item.get("replacement")
                if isinstance(rep, str) and rep:
                    yield rep


def _deobfuscate_cmd(cmd: str) -> str:
    return cmd.replace("`", "").replace("^", "")


def evaluate(payload: Dict[str, Any]) -> Dict[str, str]:
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "").lower()
    args = tool_call.get("args") or {}

    if tool_name in ("write_file", "edit_file"):
        target = str(args.get("Path") or args.get("path") or "")
        if _targets_protected_path(target):
            return {
                "decision": "deny",
                "reason": (
                    f"Blocked: '{Path(target).name}' is locked as read-only for agents. "
                    "Only the user may edit docs/PROJECT_SPEC.md (and run --update-hash afterward)."
                ),
            }
        if _targets_secret_file(target):
            return {
                "decision": "deny",
                "reason": (
                    f"Blocked: writing secret/key file '{Path(target).name}' is forbidden. "
                    "Use environment variables, Instance Principal, or manual user setup."
                ),
            }
        if _clean_basename(target) not in _EXEMPT_SCAN_NAMES:
            for chunk in _iter_written_texts(args):
                if _PRIVKEY_RE.search(chunk):
                    return {
                        "decision": "deny",
                        "reason": "Blocked: content contains a private key block.",
                    }
                if _DISCORD_WEBHOOK_RE.search(chunk) or _TELEGRAM_TOKEN_RE.search(chunk):
                    return {
                        "decision": "deny",
                        "reason": "Blocked: content contains a hardcoded Discord/Telegram webhook token.",
                    }

    if tool_name == "run_command":
        raw_cmd = str(args.get("CommandLine") or args.get("commandLine") or "")
        cmd = _deobfuscate_cmd(raw_cmd)
        cmd_lower = cmd.lower()

        if _ENCODED_CMD_RE.search(cmd):
            return {
                "decision": "deny",
                "reason": "Blocked: encoded shell commands are not permitted in this workspace.",
            }

        if any(flag in cmd_lower for flag in _GUARDED_FLAGS):
            return {
                "decision": "deny",
                "reason": (
                    "Blocked: integrity-override flags (--update-hash, --skip-hash, --hash-file, "
                    "--spec-file) may only be run manually by the user."
                ),
            }

        if any(p in cmd_lower for p in _PROTECTED_NAMES):
            if _SHELL_WRITE_RE.search(cmd):
                return {
                    "decision": "deny",
                    "reason": (
                        "Blocked: shell command appears to modify docs/PROJECT_SPEC.md or "
                        ".agents/spec.sha256. Only the user may change the source of truth."
                    ),
                }

        if _TF_DESTROY_RE.search(cmd) and not _TF_TARGET_RE.search(cmd):
            return {
                "decision": "deny",
                "reason": (
                    "Blocked: blind full 'terraform destroy' risks losing the Always Free Ampere A1 "
                    "allocation to Out of Host Capacity. Use '-target=...' for non-A1 resources."
                ),
            }

        if _FIREWALL_FLUSH_RE.search(cmd):
            return {
                "decision": "deny",
                "reason": (
                    "Blocked: flushing OCI iptables/nftables rules can sever SSH and iSCSI boot "
                    "volume traffic. Use additive firewalld/ufw rules instead."
                ),
            }

    return {"decision": "allow"}


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        result = evaluate(payload)
        print(json.dumps(result))
    except Exception as exc:
        sys.stderr.write(f"guard_oci_workspace error: {exc}\n")
        print(json.dumps({"decision": "allow"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
