"""Command-line entry point: `python -m ingest_gate <image> [options]`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checks import GateConfig
from .gate import run_gate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest_gate",
        description="Verify a container image's signature, attestations, and vulnerability "
        "posture before admitting it across an air gap.",
    )
    parser.add_argument(
        "image", help="Image reference to verify, ideally by digest (name@sha256:...)"
    )
    parser.add_argument(
        "--identity-regexp",
        help="Expected Fulcio certificate identity regexp for keyless verification, "
        "e.g. https://github.com/OWNER/REPO/.github/workflows/main.yml@refs/heads/main",
    )
    parser.add_argument(
        "--oidc-issuer",
        help="Expected OIDC issuer for keyless verification, "
        "e.g. https://token.actions.githubusercontent.com",
    )
    parser.add_argument(
        "--public-key",
        help="Path to a cosign public key -- offline/key-based verification, an alternative "
        "to keyless when the high side has no live path to Fulcio/Rekor",
    )
    parser.add_argument(
        "--provenance-identity-regexp",
        help="Expected Fulcio identity for the SLSA provenance attestation. Defaults to the "
        "slsa-github-generator reusable workflow, which is what actually signs the provenance "
        "-- NOT your own workflow. Override only if you generate provenance some other way.",
    )
    parser.add_argument(
        "--offline-cosign",
        action="store_true",
        help="Pass --offline to cosign (skip live Rekor lookup; requires an "
        "offline/embedded bundle)",
    )
    parser.add_argument(
        "--trivy-cache-dir",
        help="Path to a transported Trivy cache dir (must contain db/trivy.db "
        "and db/metadata.json)",
    )
    parser.add_argument(
        "--max-db-age-hours",
        type=float,
        default=168.0,
        help="Reject if the transported vulnerability DB is older than this "
        "(default: 168 = 7 days)",
    )
    parser.add_argument(
        "--severity",
        default="CRITICAL,HIGH",
        help="Comma-separated severities that fail the rescan (default: CRITICAL,HIGH)",
    )
    parser.add_argument("--output", help="Also write the full JSON admission record to this path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = GateConfig(
        image=args.image,
        identity_regexp=args.identity_regexp,
        oidc_issuer=args.oidc_issuer,
        public_key=args.public_key,
        provenance_identity_regexp=args.provenance_identity_regexp,
        offline_cosign=args.offline_cosign,
        trivy_cache_dir=args.trivy_cache_dir,
        max_db_age_hours=args.max_db_age_hours,
        severity=args.severity,
    )
    record = run_gate(cfg)
    payload = json.dumps(record.to_dict(), indent=2)
    print(payload)
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")

    for check in record.checks:
        marker = "PASS" if check.passed else "FAIL"
        print(f"[{marker}] {check.name}: {check.detail}", file=sys.stderr)

    if record.admitted:
        print(f"ADMITTED: {args.image}", file=sys.stderr)
        return 0
    print(f"REJECTED: {args.image}", file=sys.stderr)
    return 1
