"""Orchestrates the individual checks into one admission decision."""

from __future__ import annotations

from datetime import datetime, timezone

from . import __version__
from .checks import (
    GateConfig,
    check_db_freshness,
    check_provenance_attestation,
    check_sbom_attestation,
    check_signature,
    check_vulnerability_rescan,
)
from .models import AdmissionRecord


def run_gate(cfg: GateConfig) -> AdmissionRecord:
    """Runs every check unconditionally (best-effort) rather than
    short-circuiting on the first failure, so a rejected admission still
    produces a complete, auditable record of everything that was and wasn't
    verified -- not just whichever check happened to fail first."""
    checks = [
        check_signature(cfg),
        check_sbom_attestation(cfg),
        check_provenance_attestation(cfg),
        check_db_freshness(cfg),
        check_vulnerability_rescan(cfg),
    ]
    return AdmissionRecord(
        image=cfg.image,
        generated_at=datetime.now(timezone.utc).isoformat(),
        verifier_version=__version__,
        checks=checks,
    )
