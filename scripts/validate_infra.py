"""Gate 1: Deterministic spec-integrity, Always Free quota, security, and phase validator.

Pure Python 3 standard library only — zero external dependencies.

Usage:
  py scripts/validate_infra.py --update-hash
  py scripts/validate_infra.py --json
  py scripts/validate_infra.py --phase 1 --json
  py scripts/validate_infra.py --phase 3 --spec-file ... --hash-file ... --skip-hash
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SPEC_PATH = ROOT / "docs" / "PROJECT_SPEC.md"
DEFAULT_HASH_PATH = ROOT / ".agents" / "spec.sha256"

CORE_REQUIRED_FILES = [
    "AGENTS.md",
    "README.md",
    ".gitignore",
    "docs/PROJECT_SPEC.md",
    "docs/ARCHITECTURE.md",
    "docs/RUNBOOK.md",
    "docs/RETRO_LOG.md",
    ".agents/skills/oci-lab-builder/SKILL.md",
]

PHASE_REQUIRED_FILES: Dict[int, List[str]] = {
    1: [
        "terraform/provider.tf",
        "terraform/variables.tf",
        "terraform/network.tf",
        "terraform/iam.tf",
        "terraform/storage.tf",
        "terraform/backend.tf",
        "terraform/outputs.tf",
    ],
    2: [
        "terraform/compute.tf",
        "terraform/loadbalancer.tf",
        "ansible/ansible.cfg",
        "ansible/inventory.ini.tpl",
        "ansible/playbook-harden.yml",
    ],
    3: [
        "ansible/playbook-observability.yml",
        "observability/docker-compose.yml",
        "observability/prometheus.yml",
        "observability/loki-config.yml",
        "observability/alloy-config.alloy",
        "scripts/backup-to-objectstorage.sh",
    ],
    4: [
        "docs/postmortem-example.md",
        "README.md",
    ],
}

SELF_EXEMPT_FILES = {
    "validate_infra.py",
    "guard_oci_workspace.py",
    "build_and_review.py",
    "compact_output.py",
}

SCAN_DIRS = ("terraform", "ansible", "observability", "scripts")
ALLOWED_REGION = "ap-singapore-1"

# Secret & key leak patterns (constructed safely so source files don't self-trigger)
_PRIVKEY_RE = re.compile(r"-----BEGIN\s+[A-Z0-9 ]*PRIVATE KEY-----")
_DISCORD_WEBHOOK_RE = re.compile(
    r"https?://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]{20,}",
    re.IGNORECASE,
)
_TELEGRAM_TOKEN_RE = re.compile(
    r"https?://api\.telegram\.org/bot\d+:[A-Za-z0-9_-]{20,}",
    re.IGNORECASE,
)
_OCI_KEY_FILE_RE = re.compile(
    r"(?:key_file|private_key_path)\s*=\s*['\"][^'\"]*\.pem['\"]",
    re.IGNORECASE,
)
_OCI_API_KEY_NAME_RE = re.compile(r"oci_api_key\.pem", re.IGNORECASE)

# Terraform Always Free & security patterns
_TF_REGION_RE = re.compile(r'\bregion\s*=\s*"([a-z]{2}-[a-z0-9-]+-\d+)"')
_TF_OCPUS_RE = re.compile(r"\bocpus\s*=\s*(\d+(?:\.\d+)?)")
_TF_MEM_RE = re.compile(r"\bmemory_in_gbs\s*=\s*(\d+(?:\.\d+)?)")
_TF_LB_BW_RE = re.compile(r"\bmaximum_bandwidth_in_mbps\s*=\s*(\d+)")
_TF_BOOT_GB_RE = re.compile(r"\bboot_volume_size_in_gbs\s*=\s*(\d+)")
_TF_NSG_RULE_START_RE = re.compile(
    r'resource\s+"oci_core_network_security_group_security_rule"\s+"([^"]+)"\s*\{'
)
_TF_PORT_VAL_RE = re.compile(r"\b(?:min|max)\s*=\s*(\d+)")

# Ansible & shell safety patterns
_FIREWALL_FLUSH_RE = re.compile(
    r"(?:\biptables\s+(?:-F\b|--flush\b)|\bnft\s+flush\s+ruleset\b)",
    re.IGNORECASE,
)

# Observability patterns
_DEPRECATED_IMAGE_RE = re.compile(
    r"(?:image\s*:\s*['\"]?[^\s'\"]*(?:promtail|wazuh)[^\s'\"]*|docker\.io/grafana/promtail)",
    re.IGNORECASE,
)
_LATEST_TAG_RE = re.compile(r"image\s*:\s*['\"]?[^\s'\"]+:latest\b", re.IGNORECASE)
_GRAFANA_OPEN_PORT_RE = re.compile(
    r"(?:0\.0\.0\.0:3000|['\"]3000:3000['\"]|^\s*-\s*3000:3000\s*$)",
    re.IGNORECASE | re.MULTILINE,
)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_hash(spec_path: Path, hash_path: Path) -> str:
    digest = _sha256_file(spec_path)
    hash_path.parent.mkdir(parents=True, exist_ok=True)
    hash_path.write_text(f"{digest}  docs/PROJECT_SPEC.md\n", encoding="utf-8")
    return digest


def _verify_hash(spec_path: Path, hash_path: Path) -> Tuple[bool, Optional[str]]:
    if not spec_path.is_file():
        return False, f"Spec file missing: {spec_path.as_posix()}"
    if not hash_path.is_file():
        return False, (
            f"Spec hash file missing: {hash_path.as_posix()}. "
            "Human user must run: py scripts/validate_infra.py --update-hash"
        )
    expected = hash_path.read_text(encoding="utf-8").strip().split()[0].lower()
    actual = _sha256_file(spec_path).lower()
    if actual != expected:
        return False, (
            "docs/PROJECT_SPEC.md SHA-256 mismatch! "
            f"expected={expected[:12]}... actual={actual[:12]}... "
            "Only the human user may edit PROJECT_SPEC.md and run --update-hash."
        )
    return True, None


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _extract_hcl_blocks(text: str, start_re: re.Pattern[str]) -> List[Tuple[str, str]]:
    blocks: List[Tuple[str, str]] = []
    for match in start_re.finditer(text):
        label = match.group(1)
        idx = match.end()
        depth = 1
        while idx < len(text) and depth > 0:
            ch = text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        blocks.append((label, text[match.start() : idx]))
    return blocks


def _scan_secrets(path: Path, text: str, errors: List[str]) -> None:
    r = _rel(path)
    if _PRIVKEY_RE.search(text):
        errors.append(f"[secret] Private key header detected in {r}")
    if _DISCORD_WEBHOOK_RE.search(text):
        errors.append(f"[secret] Hardcoded Discord webhook URL/token detected in {r}")
    if _TELEGRAM_TOKEN_RE.search(text):
        errors.append(f"[secret] Hardcoded Telegram bot token URL detected in {r}")
    if _OCI_KEY_FILE_RE.search(text) or _OCI_API_KEY_NAME_RE.search(text):
        errors.append(f"[secret] Hardcoded OCI API key path detected in {r}")


def _scan_terraform(path: Path, text: str, errors: List[str], warnings: List[str]) -> None:
    r = _rel(path)
    for m in _TF_REGION_RE.finditer(text):
        reg = m.group(1)
        if reg != ALLOWED_REGION:
            errors.append(f"[region] Non-locked region '{reg}' in {r} (must be '{ALLOWED_REGION}')")

    if "A1.Flex" in text or "a1" in path.stem.lower() or "compute" in path.stem.lower():
        for m in _TF_OCPUS_RE.finditer(text):
            val = float(m.group(1))
            if val > 2:
                errors.append(f"[quota] Ampere A1 ocpus={val:g} exceeds Always Free max 2 in {r}")
        for m in _TF_MEM_RE.finditer(text):
            val = float(m.group(1))
            if val > 12:
                errors.append(f"[quota] Ampere A1 memory_in_gbs={val:g} exceeds Always Free max 12 in {r}")

    for m in _TF_LB_BW_RE.finditer(text):
        val = int(m.group(1))
        if val > 10:
            errors.append(f"[quota] Load Balancer bandwidth {val} Mbps exceeds Always Free max 10 in {r}")

    for m in _TF_BOOT_GB_RE.finditer(text):
        val = int(m.group(1))
        if val > 200:
            errors.append(f"[quota] boot_volume_size_in_gbs={val} exceeds Always Free 200 GB limit in {r}")

    for label, block in _extract_hcl_blocks(text, _TF_NSG_RULE_START_RE):
        if re.search(r'\bdirection\s*=\s*"INGRESS"', block) and re.search(
            r'\bsource\s*=\s*"0\.0\.0\.0/0"', block
        ):
            ports = [int(p) for p in _TF_PORT_VAL_RE.findall(block)]
            # Check direct matches or ranges covering 22 or 3000
            for forbidden in (22, 3000):
                if forbidden in ports:
                    errors.append(
                        f"[nsg] Rule '{label}' in {r} exposes port {forbidden} to 0.0.0.0/0"
                    )
                elif len(ports) >= 2 and min(ports) <= forbidden <= max(ports):
                    errors.append(
                        f"[nsg] Rule '{label}' in {r} exposes port range covering {forbidden} to 0.0.0.0/0"
                    )

    if path.name == "compute.tf" and "fault_domain" in text:
        warnings.append(
            f"[capacity] {r} sets fault_domain explicitly; leaving it unset improves A1 capacity odds."
        )


def _scan_ansible_or_shell(path: Path, text: str, errors: List[str], warnings: List[str]) -> None:
    r = _rel(path)
    if _FIREWALL_FLUSH_RE.search(text):
        errors.append(
            f"[firewall] Destructive firewall flush (iptables -F / nft flush ruleset) detected in {r}"
        )
    if path.name == "backup-to-objectstorage.sh":
        if "--auth instance_principal" not in text:
            warnings.append(
                f"[iam] {r} does not reference '--auth instance_principal' for keyless OCI uploads."
            )
        if "set -euo pipefail" not in text:
            warnings.append(f"[shell] {r} should include 'set -euo pipefail'.")


def _scan_observability(path: Path, text: str, errors: List[str], warnings: List[str]) -> None:
    r = _rel(path)
    if _DEPRECATED_IMAGE_RE.search(text):
        errors.append(
            f"[observability] Forbidden deprecated/oversized image (promtail/wazuh) detected in {r}"
        )
    if path.suffix.lower() in (".yml", ".yaml"):
        if _LATEST_TAG_RE.search(text):
            warnings.append(f"[observability] Unpinned ':latest' image tag detected in {r}")
        if _GRAFANA_OPEN_PORT_RE.search(text):
            warnings.append(
                f"[security] Grafana port 3000 appears bound publicly in {r}; prefer '127.0.0.1:3000:3000'."
            )


def run_validation(
    spec_path: Path,
    hash_path: Path,
    phase: Optional[int],
    skip_hash: bool,
) -> Dict[str, object]:
    errors: List[str] = []
    warnings: List[str] = []
    checked_files = 0

    if skip_hash:
        spec_hash_ok = True
        warnings.append("[hash] SHA-256 spec check skipped via --skip-hash.")
    else:
        spec_hash_ok, hash_err = _verify_hash(spec_path, hash_path)
        if hash_err:
            errors.append(f"[hash] {hash_err}")

    for rel_path in CORE_REQUIRED_FILES:
        p = ROOT / rel_path
        checked_files += 1
        if not p.is_file():
            errors.append(f"[missing] Required core file missing: {rel_path}")

    if phase is not None:
        for rel_path in PHASE_REQUIRED_FILES.get(phase, []):
            p = ROOT / rel_path
            checked_files += 1
            if not p.is_file():
                errors.append(f"[missing] Phase {phase} required file missing: {rel_path}")

    for folder in SCAN_DIRS:
        base = ROOT / folder
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            if p.name in SELF_EXEMPT_FILES:
                continue
            if any(part in ("__pycache__", ".terraform") for part in p.parts):
                continue
            if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".docx", ".pyc"):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError as exc:
                warnings.append(f"[io] Could not read {_rel(p)}: {exc}")
                continue

            checked_files += 1
            _scan_secrets(p, text, errors)

            if folder == "terraform" and p.suffix.lower() == ".tf":
                _scan_terraform(p, text, errors, warnings)
            elif folder == "ansible" and p.suffix.lower() in (".yml", ".yaml"):
                _scan_ansible_or_shell(p, text, errors, warnings)
            elif folder == "scripts" and p.suffix.lower() == ".sh":
                _scan_ansible_or_shell(p, text, errors, warnings)
            elif folder == "observability":
                _scan_observability(p, text, errors, warnings)

    passed = len(errors) == 0
    return {
        "passed": passed,
        "phase": phase,
        "spec_hash_ok": spec_hash_ok,
        "errors": errors,
        "warnings": warnings,
        "checked_files": checked_files,
    }


def main() -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="Gate 1 deterministic validator for OCI Cloud Lab.")
    parser.add_argument("--update-hash", action="store_true", help="Recompute and save .agents/spec.sha256.")
    parser.add_argument("--phase", type=int, choices=[1, 2, 3, 4], help="Validate required files for a phase.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument("--compact", action="store_true", help="Emit compact single-line JSON (use with --json).")
    parser.add_argument("--skip-hash", action="store_true", help="Skip SHA-256 verification (manual use only).")
    parser.add_argument("--spec-file", type=Path, default=DEFAULT_SPEC_PATH, help="Override PROJECT_SPEC.md path.")
    parser.add_argument("--hash-file", type=Path, default=DEFAULT_HASH_PATH, help="Override spec.sha256 path.")
    args = parser.parse_args()

    if args.update_hash:
        if not args.spec_file.is_file():
            print(f"Error: spec file not found: {args.spec_file}", file=sys.stderr)
            return 1
        digest = _write_hash(args.spec_file, args.hash_file)
        print(f"Updated {args.hash_file.as_posix()} -> {digest}")
        return 0

    result = run_validation(
        spec_path=args.spec_file,
        hash_path=args.hash_file,
        phase=args.phase,
        skip_hash=args.skip_hash,
    )

    if args.json:
        if args.compact:
            print(json.dumps(result, separators=(",", ":")))
        else:
            print(json.dumps(result, indent=2))
    else:
        status = "PASS" if result["passed"] else "FAIL"
        print(f"Gate 1 Validation: {status} (checked {result['checked_files']} files, phase={result['phase']})")
        for e in result["errors"]:
            print(f"  ERROR: {e}")
        for w in result["warnings"]:
            print(f"  WARN:  {w}")

    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
