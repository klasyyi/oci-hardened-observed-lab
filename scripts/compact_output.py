"""Lossless CLI output compactor for Terraform, Ansible, and generic command logs.

Pure Python 3 standard library only — inspired by rtk-ai/rtk, scoped strictly to
this workspace with zero external binaries and zero MCP schema overhead.

Usage:
  terraform plan -no-color | py scripts/compact_output.py --mode terraform
  ansible-playbook playbook.yml | py scripts/compact_output.py --mode ansible
  py scripts/compact_output.py --mode auto --max-lines 120 path/to/output.log
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

# Terraform noise patterns (state refresh chatter only — never diffs/errors/plans)
_TF_NOISE_RE = re.compile(
    r"^(?:"
    r".*:\s+Refreshing state\.\.\.(?:\s+.*)?$"
    r"|.*:\s+Reading\.\.\.(?:\s+.*)?$"
    r"|.*:\s+Read complete after\s+.*$"
    r"|.*:\s+Preparing import\.\.\.(?:\s+.*)?$"
    r"|Acquiring state lock\..*$"
    r"|Releasing state lock\..*$"
    r")"
)

# Ansible noise/signal patterns
_ANSIBLE_PLAY_RE = re.compile(r"^PLAY\s+\[")
_ANSIBLE_TASK_RE = re.compile(r"^TASK\s+\[")
_ANSIBLE_RECAP_RE = re.compile(r"^PLAY RECAP\s*\*+")
_ANSIBLE_SIGNAL_RE = re.compile(
    r"^(?:changed:|fatal:|failed:|unreachable:|\[WARNING\]:|\[ERROR\]:|\s*msg:|ERROR!)"
)
_ANSIBLE_NOISE_RE = re.compile(r"^(?:ok:|skipping:|included:)")


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _detect_mode(lines: List[str]) -> str:
    joined = "\n".join(lines[:120])
    if (
        "PLAY [" in joined
        or "PLAY RECAP" in joined
        or re.search(r"^TASK\s+\[", joined, re.MULTILINE)
    ):
        return "ansible"
    if (
        "Refreshing state..." in joined
        or "Terraform will perform the following actions" in joined
        or re.search(r"^Plan:\s+\d+\s+to add", joined, re.MULTILINE)
        or "Changes to Outputs:" in joined
    ):
        return "terraform"
    return "generic"


def _compact_terraform(lines: List[str]) -> List[str]:
    out: List[str] = []
    prev_blank = False
    for raw in lines:
        s = raw.rstrip()
        stripped = s.strip()
        if _TF_NOISE_RE.match(stripped):
            continue
        if not stripped:
            if not prev_blank and out:
                out.append("")
            prev_blank = True
            continue
        prev_blank = False
        out.append(s)
    # Trim trailing blank
    while out and not out[-1].strip():
        out.pop()
    return out


def _compact_ansible(lines: List[str]) -> List[str]:
    out: List[str] = []
    in_recap = False
    pending_task: str | None = None
    task_had_signal = False
    ok_skipped_count = 0

    def _flush_ok_note() -> None:
        nonlocal ok_skipped_count
        if ok_skipped_count > 0:
            out.append(f"  ... ({ok_skipped_count} unchanged ok/skipping line(s) omitted)")
            ok_skipped_count = 0

    for raw in lines:
        s = raw.rstrip()
        stripped = s.strip()

        if _ANSIBLE_RECAP_RE.match(stripped):
            _flush_ok_note()
            in_recap = True
            pending_task = None
            out.append(s)
            continue

        if in_recap:
            if stripped:
                out.append(s)
            continue

        if _ANSIBLE_PLAY_RE.match(stripped):
            _flush_ok_note()
            pending_task = None
            task_had_signal = False
            out.append(s)
            continue

        if _ANSIBLE_TASK_RE.match(stripped):
            pending_task = s
            task_had_signal = False
            continue

        if _ANSIBLE_NOISE_RE.match(stripped):
            ok_skipped_count += 1
            continue

        if _ANSIBLE_SIGNAL_RE.match(stripped):
            if pending_task is not None and not task_had_signal:
                _flush_ok_note()
                out.append(pending_task)
                task_had_signal = True
            out.append(s)
            continue

        if stripped and (task_had_signal or pending_task is None):
            out.append(s)

    _flush_ok_note()
    return out


def _compact_generic(lines: List[str], max_lines: int) -> List[str]:
    deduped: List[str] = []
    prev_blank = False
    prev_line: str | None = None
    dup_count = 0

    def _flush_dup() -> None:
        nonlocal dup_count
        if dup_count > 0:
            deduped.append(f"... (previous line repeated {dup_count} more time(s))")
            dup_count = 0

    for raw in lines:
        s = raw.rstrip()
        if not s.strip():
            _flush_dup()
            if not prev_blank and deduped:
                deduped.append("")
            prev_blank = True
            prev_line = None
            continue
        prev_blank = False
        if s == prev_line:
            dup_count += 1
            continue
        _flush_dup()
        deduped.append(s)
        prev_line = s
    _flush_dup()

    while deduped and not deduped[-1].strip():
        deduped.pop()

    if max_lines > 0 and len(deduped) > max_lines:
        head = max(1, (max_lines * 2) // 3)
        tail = max(1, max_lines - head)
        omitted = len(deduped) - head - tail
        if omitted > 0:
            return deduped[:head] + [f"... ({omitted} line(s) omitted) ..."] + deduped[-tail:]
    return deduped


def compact_text(text: str, mode: str = "auto", max_lines: int = 120) -> Tuple[str, int, int, str]:
    cleaned = _strip_ansi(text)
    lines = cleaned.splitlines()
    in_count = len(lines)
    chosen = _detect_mode(lines) if mode == "auto" else mode

    if chosen == "terraform":
        result_lines = _compact_terraform(lines)
    elif chosen == "ansible":
        result_lines = _compact_ansible(lines)
    else:
        result_lines = _compact_generic(lines, max_lines)

    out_count = len(result_lines)
    body = "\n".join(result_lines)
    if out_count < in_count:
        footer = f"\n[compact_output: {in_count} -> {out_count} lines, mode={chosen}]"
        return body + footer, in_count, out_count, chosen
    return body, in_count, out_count, chosen


def main() -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="Lossless CLI output compactor for Terraform/Ansible/logs.")
    parser.add_argument("file", nargs="?", type=Path, help="Optional input file (defaults to stdin).")
    parser.add_argument(
        "--mode",
        choices=["auto", "terraform", "ansible", "generic"],
        default="auto",
        help="Compaction mode (default: auto).",
    )
    parser.add_argument(
        "--max-lines",
        type=int,
        default=120,
        help="Max output lines in generic mode (default: 120; 0 disables truncation).",
    )
    args = parser.parse_args()

    if args.file is not None:
        raw = args.file.read_text(encoding="utf-8", errors="replace")
    else:
        raw = sys.stdin.read()

    out, _, _, _ = compact_text(raw, mode=args.mode, max_lines=args.max_lines)
    if out:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
