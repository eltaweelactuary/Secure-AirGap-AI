"""Data shapes for the ingest gate's checks and admission decisions."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CheckResult:
    """The outcome of one admission check.

    `passed` is the only field the gate's decision logic looks at; `detail`
    and `evidence` exist purely to make the admission record human-readable
    and auditable after the fact. Every check here is a hard gate -- if that
    changes (e.g. a genuinely advisory-only check), that's the moment to add
    a `hard_gate` flag back, not before.
    """

    name: str
    passed: bool
    detail: str
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "passed": self.passed,
            "detail": self.detail,
            "evidence": self.evidence,
        }


@dataclass
class AdmissionRecord:
    """The full, signable record of one ingest decision."""

    image: str
    generated_at: str
    verifier_version: str
    checks: list[CheckResult]

    @property
    def admitted(self) -> bool:
        return all(check.passed for check in self.checks)

    def to_dict(self) -> dict:
        return {
            "image": self.image,
            "generated_at": self.generated_at,
            "verifier_version": self.verifier_version,
            "admitted": self.admitted,
            "checks": [check.to_dict() for check in self.checks],
        }
