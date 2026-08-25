"""The individual admission checks. Each takes a GateConfig and returns one
CheckResult; none of them raise on a failed or missing tool -- see runner.py.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .models import CheckResult
from .runner import run_tool

# The SLSA provenance attestation is NOT signed by this repository's workflow.
# slsa-github-generator runs the container generator as an isolated reusable
# workflow (that isolation is the whole point -- see the `provenance` job in
# .github/workflows/main.yml), so Fulcio issues the certificate to the
# GENERATOR's identity, not the caller's. Verifying provenance with the
# caller's identity therefore rejects every artifact this pipeline produces.
# Pattern and version confirmed against the generator's own README for
# v2.0.0, which also documents the predicate as slsa.dev/provenance/v0.2
# (hence cosign --type slsaprovenance, not slsaprovenance1).
DEFAULT_PROVENANCE_IDENTITY_REGEXP = (
    r"^https://github\.com/slsa-framework/slsa-github-generator"
    r"/\.github/workflows/generator_container_slsa3\.yml@refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$"
)


@dataclass
class GateConfig:
    image: str
    identity_regexp: str | None = None
    oidc_issuer: str | None = None
    public_key: str | None = None
    provenance_identity_regexp: str | None = None
    offline_cosign: bool = False
    trivy_cache_dir: str | None = None
    max_db_age_hours: float = 168.0
    severity: str = "CRITICAL,HIGH"

    @property
    def keyless(self) -> bool:
        return bool(self.identity_regexp and self.oidc_issuer)


def _cosign_identity_args(cfg: GateConfig, identity_regexp: str | None = None) -> list[str]:
    """Build cosign identity flags.

    `identity_regexp` overrides the configured caller identity for artifacts
    signed by a different party -- currently only the SLSA provenance, see
    DEFAULT_PROVENANCE_IDENTITY_REGEXP. Public-key mode ignores it: that mode
    exists for a high side that re-signs artifacts with its own internal key,
    where every artifact carries the same key regardless of who built it.
    """
    if cfg.public_key:
        return ["--key", cfg.public_key]
    args = [
        "--certificate-identity-regexp",
        identity_regexp or cfg.identity_regexp,
        "--certificate-oidc-issuer",
        cfg.oidc_issuer,
    ]
    if cfg.offline_cosign:
        args.append("--offline")
    return args


def check_signature(cfg: GateConfig) -> CheckResult:
    """The image must carry a signature from the expected identity. This is
    the first gate: everything else this tool checks is only meaningful if
    the artifact actually came from the pipeline it claims to."""
    if not (cfg.public_key or cfg.keyless):
        return CheckResult(
            name="signature",
            passed=False,
            detail="No verification method configured (need --public-key, or "
            "both --identity-regexp and --oidc-issuer)",
        )
    args = ["cosign", "verify", *_cosign_identity_args(cfg), cfg.image]
    run = run_tool(args)
    if run.tool_missing:
        return CheckResult(
            name="signature", passed=False, detail=run.stderr, evidence={"tool": "cosign"}
        )
    if not run.ok:
        return CheckResult(
            name="signature",
            passed=False,
            detail=f"cosign verify failed: {run.stderr.strip()[-500:]}",
        )
    return CheckResult(
        name="signature",
        passed=True,
        detail="Signature verified",
        evidence={"cosign_stdout": run.stdout.strip()[-2000:]},
    )


def _check_attestation(
    cfg: GateConfig,
    predicate_type: str,
    name: str,
    identity_regexp: str | None = None,
) -> CheckResult:
    args = [
        "cosign",
        "verify-attestation",
        "--type",
        predicate_type,
        *_cosign_identity_args(cfg, identity_regexp),
        cfg.image,
    ]
    run = run_tool(args)
    if run.tool_missing:
        return CheckResult(name=name, passed=False, detail=run.stderr, evidence={"tool": "cosign"})
    if not run.ok:
        return CheckResult(
            name=name,
            passed=False,
            detail=f"no valid {predicate_type} attestation: {run.stderr.strip()[-500:]}",
        )
    return CheckResult(name=name, passed=True, detail=f"{predicate_type} attestation verified")


def check_sbom_attestation(cfg: GateConfig) -> CheckResult:
    return _check_attestation(cfg, predicate_type="spdx", name="sbom-attestation")


def check_provenance_attestation(cfg: GateConfig) -> CheckResult:
    return _check_attestation(
        cfg,
        predicate_type="slsaprovenance",
        name="provenance-attestation",
        identity_regexp=cfg.provenance_identity_regexp or DEFAULT_PROVENANCE_IDENTITY_REGEXP,
    )


def check_db_freshness(cfg: GateConfig) -> CheckResult:
    """A vulnerability rescan against a stale DB can report a clean image
    while missing every CVE published since the DB was last refreshed --
    silently, with no signal that anything is wrong. This check makes that
    failure mode loud instead of silent."""
    if not cfg.trivy_cache_dir:
        return CheckResult(
            name="vulnerability-db-freshness",
            passed=False,
            detail="No --trivy-cache-dir configured",
        )
    metadata_path = Path(cfg.trivy_cache_dir) / "db" / "metadata.json"
    if not metadata_path.exists():
        return CheckResult(
            name="vulnerability-db-freshness",
            passed=False,
            detail=f"No DB metadata at {metadata_path} -- cannot verify freshness of an "
            "unknown or missing DB",
        )
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        updated_at = datetime.fromisoformat(metadata["UpdatedAt"].replace("Z", "+00:00"))
    except (OSError, KeyError, ValueError) as error:
        return CheckResult(
            name="vulnerability-db-freshness",
            passed=False,
            detail=f"Could not parse {metadata_path}: {error}",
        )
    age_hours = (datetime.now(timezone.utc) - updated_at).total_seconds() / 3600
    if age_hours > cfg.max_db_age_hours:
        return CheckResult(
            name="vulnerability-db-freshness",
            passed=False,
            detail=(
                f"DB last updated {age_hours:.1f}h ago, exceeds the {cfg.max_db_age_hours:.1f}h "
                "threshold -- a clean rescan against this DB would prove nothing about current CVEs"
            ),
            evidence={"updated_at": metadata["UpdatedAt"], "age_hours": round(age_hours, 1)},
        )
    return CheckResult(
        name="vulnerability-db-freshness",
        passed=True,
        detail=f"DB last updated {age_hours:.1f}h ago (threshold: {cfg.max_db_age_hours:.1f}h)",
        evidence={"updated_at": metadata["UpdatedAt"], "age_hours": round(age_hours, 1)},
    )


def check_vulnerability_rescan(cfg: GateConfig) -> CheckResult:
    """Independently rescan with the transported DB rather than trusting the
    low side's CI scan result at face value -- defense in depth against a
    compromised or bypassed low-side pipeline."""
    if not cfg.trivy_cache_dir:
        return CheckResult(
            name="vulnerability-rescan", passed=False, detail="No --trivy-cache-dir configured"
        )
    args = [
        "trivy",
        "image",
        "--cache-dir",
        cfg.trivy_cache_dir,
        "--skip-db-update",
        "--skip-java-db-update",
        "--exit-code",
        "1",
        "--ignore-unfixed",
        "--severity",
        cfg.severity,
        cfg.image,
    ]
    run = run_tool(args, timeout=600)
    if run.tool_missing:
        return CheckResult(
            name="vulnerability-rescan", passed=False, detail=run.stderr, evidence={"tool": "trivy"}
        )
    if run.returncode == 0:
        return CheckResult(
            name="vulnerability-rescan",
            passed=True,
            detail=f"No fixable {cfg.severity} vulnerabilities found",
        )
    if run.returncode == 1:
        return CheckResult(
            name="vulnerability-rescan",
            passed=False,
            detail=f"Fixable {cfg.severity} vulnerabilities found on independent rescan",
            evidence={"trivy_stdout": run.stdout.strip()[-4000:]},
        )
    return CheckResult(
        name="vulnerability-rescan",
        passed=False,
        detail=f"trivy exited {run.returncode} (tool/environment error, not a vulnerability "
        f"verdict): {run.stderr.strip()[-500:]}",
    )
