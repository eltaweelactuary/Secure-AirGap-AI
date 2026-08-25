"""Unit tests for the ingest gate. External tools (cosign, trivy) are mocked
at the subprocess boundary (see ingest_gate/runner.py) so this suite verifies
the gate's own decision logic without needing those tools installed. A
separate, manually-run live smoke test exercises the real tools end to end.
"""

import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from ingest_gate.checks import (
    DEFAULT_PROVENANCE_IDENTITY_REGEXP,
    GateConfig,
    check_db_freshness,
    check_provenance_attestation,
    check_sbom_attestation,
    check_signature,
    check_vulnerability_rescan,
)
from ingest_gate.cli import build_parser, main
from ingest_gate.gate import run_gate
from ingest_gate.models import AdmissionRecord, CheckResult
from ingest_gate.runner import run_tool


def _completed(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(
        args=["x"], returncode=returncode, stdout=stdout, stderr=stderr
    )


class TestRunTool:
    def test_missing_binary_is_reported_without_raising(self):
        result = run_tool(["definitely-not-a-real-binary-xyz"])
        assert result.ok is False
        assert result.tool_missing is True

    @patch("ingest_gate.runner.subprocess.run")
    def test_nonzero_exit_is_not_ok_but_does_not_raise(self, mock_run):
        mock_run.return_value = _completed(returncode=1, stderr="boom")
        with patch("ingest_gate.runner.shutil.which", return_value="/usr/bin/x"):
            result = run_tool(["x"])
        assert result.ok is False
        assert result.returncode == 1
        assert result.tool_missing is False

    @patch(
        "ingest_gate.runner.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd="x", timeout=5),
    )
    def test_timeout_is_reported_without_raising(self, _mock_run):
        with patch("ingest_gate.runner.shutil.which", return_value="/usr/bin/x"):
            result = run_tool(["x"], timeout=5)
        assert result.ok is False
        assert "timed out" in result.stderr


class TestCheckSignature:
    def test_no_verification_method_configured_fails_without_shelling_out(self):
        cfg = GateConfig(image="img@sha256:aaa")
        with patch("ingest_gate.checks.run_tool") as mock_run_tool:
            result = check_signature(cfg)
        mock_run_tool.assert_not_called()
        assert result.passed is False

    @patch("ingest_gate.checks.run_tool")
    def test_successful_keyless_verification_passes(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        mock_run_tool.return_value.stdout = "[]"
        cfg = GateConfig(
            image="img@sha256:aaa",
            identity_regexp="https://github.com/org/repo/.*",
            oidc_issuer="https://token.actions.githubusercontent.com",
        )
        result = check_signature(cfg)
        assert result.passed is True
        called_args = mock_run_tool.call_args[0][0]
        assert called_args[:2] == ["cosign", "verify"]
        assert "--certificate-identity-regexp" in called_args

    @patch("ingest_gate.checks.run_tool")
    def test_public_key_mode_uses_key_flag_not_identity_flags(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        mock_run_tool.return_value.stdout = ""
        cfg = GateConfig(image="img@sha256:aaa", public_key="/keys/cosign.pub")
        check_signature(cfg)
        called_args = mock_run_tool.call_args[0][0]
        assert "--key" in called_args
        assert "/keys/cosign.pub" in called_args
        assert "--certificate-identity-regexp" not in called_args

    @patch("ingest_gate.checks.run_tool")
    def test_failed_verification_fails_closed(self, mock_run_tool):
        mock_run_tool.return_value.ok = False
        mock_run_tool.return_value.tool_missing = False
        mock_run_tool.return_value.stderr = "no matching signatures"
        cfg = GateConfig(image="img@sha256:aaa", public_key="/keys/cosign.pub")
        result = check_signature(cfg)
        assert result.passed is False
        assert "no matching signatures" in result.detail

    @patch("ingest_gate.checks.run_tool")
    def test_missing_cosign_binary_fails_closed(self, mock_run_tool):
        mock_run_tool.return_value.ok = False
        mock_run_tool.return_value.tool_missing = True
        mock_run_tool.return_value.stderr = "'cosign' is not installed or not on PATH"
        cfg = GateConfig(image="img@sha256:aaa", public_key="/keys/cosign.pub")
        result = check_signature(cfg)
        assert result.passed is False


class TestAttestationChecks:
    @patch("ingest_gate.checks.run_tool")
    def test_sbom_attestation_uses_spdx_predicate_type(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        cfg = GateConfig(image="img@sha256:aaa", public_key="/keys/cosign.pub")
        result = check_sbom_attestation(cfg)
        assert result.passed is True
        called_args = mock_run_tool.call_args[0][0]
        assert called_args[:2] == ["cosign", "verify-attestation"]
        assert "spdx" in called_args

    @patch("ingest_gate.checks.run_tool")
    def test_provenance_attestation_uses_slsa_predicate_type(self, mock_run_tool):
        mock_run_tool.return_value.ok = False
        mock_run_tool.return_value.tool_missing = False
        mock_run_tool.return_value.stderr = "no matching attestations"
        cfg = GateConfig(image="img@sha256:aaa", public_key="/keys/cosign.pub")
        result = check_provenance_attestation(cfg)
        assert result.passed is False
        called_args = mock_run_tool.call_args[0][0]
        assert "slsaprovenance" in called_args


class TestProvenanceSignerIdentity:
    """Regression guard for a real defect: every check shared one identity.

    The image signature and SBOM attestation are signed by THIS repository's
    workflow, but slsa-github-generator signs the provenance with its OWN
    reusable-workflow identity. Passing the caller identity to the provenance
    check made it reject 100% of artifacts this pipeline produces -- the
    documented admission command could never succeed. These tests fail if the
    two identities are ever collapsed back together.
    """

    CALLER = r"^https://github\.com/eltaweelactuary/Secure-AirGap-AI/.*$"

    def _cfg(self, **kw):
        return GateConfig(
            image="img@sha256:aaa",
            identity_regexp=self.CALLER,
            oidc_issuer="https://token.actions.githubusercontent.com",
            **kw,
        )

    def _identity_in(self, mock_run_tool):
        argv = mock_run_tool.call_args[0][0]
        return argv[argv.index("--certificate-identity-regexp") + 1]

    @patch("ingest_gate.checks.run_tool")
    def test_signature_uses_the_caller_identity(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        mock_run_tool.return_value.stdout = ""
        check_signature(self._cfg())
        assert self._identity_in(mock_run_tool) == self.CALLER

    @patch("ingest_gate.checks.run_tool")
    def test_sbom_attestation_uses_the_caller_identity(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        check_sbom_attestation(self._cfg())
        assert self._identity_in(mock_run_tool) == self.CALLER

    @patch("ingest_gate.checks.run_tool")
    def test_provenance_uses_the_generator_identity_not_the_caller(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        check_provenance_attestation(self._cfg())
        used = self._identity_in(mock_run_tool)
        assert used == DEFAULT_PROVENANCE_IDENTITY_REGEXP
        assert used != self.CALLER, "provenance must not be verified with the caller identity"

    @patch("ingest_gate.checks.run_tool")
    def test_provenance_identity_is_overridable(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        check_provenance_attestation(self._cfg(provenance_identity_regexp="^custom$"))
        assert self._identity_in(mock_run_tool) == "^custom$"

    @patch("ingest_gate.checks.run_tool")
    def test_public_key_mode_ignores_identity_flags_entirely(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        check_provenance_attestation(
            GateConfig(image="img@sha256:aaa", public_key="/keys/cosign.pub")
        )
        argv = mock_run_tool.call_args[0][0]
        assert "--key" in argv
        assert "--certificate-identity-regexp" not in argv

    def test_default_regex_matches_the_real_generator_and_rejects_impostors(self):
        real = (
            "https://github.com/slsa-framework/slsa-github-generator"
            "/.github/workflows/generator_container_slsa3.yml@refs/tags/v2.0.0"
        )
        impostor = (
            "https://github.com/attacker/slsa-github-generator"
            "/.github/workflows/generator_container_slsa3.yml@refs/tags/v2.0.0"
        )
        assert re.match(DEFAULT_PROVENANCE_IDENTITY_REGEXP, real)
        assert not re.match(DEFAULT_PROVENANCE_IDENTITY_REGEXP, impostor)


class TestDbFreshness:
    def _write_metadata(self, tmp_path, updated_at: datetime):
        db_dir = tmp_path / "db"
        db_dir.mkdir()
        (db_dir / "metadata.json").write_text(
            json.dumps({"Version": 2, "UpdatedAt": updated_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ")}),
            encoding="utf-8",
        )
        return str(tmp_path)

    def test_fresh_db_passes(self, tmp_path):
        cache_dir = self._write_metadata(tmp_path, datetime.now(timezone.utc) - timedelta(hours=2))
        cfg = GateConfig(image="img", trivy_cache_dir=cache_dir, max_db_age_hours=24)
        result = check_db_freshness(cfg)
        assert result.passed is True

    def test_stale_db_fails_closed(self, tmp_path):
        cache_dir = self._write_metadata(
            tmp_path, datetime.now(timezone.utc) - timedelta(hours=200)
        )
        cfg = GateConfig(image="img", trivy_cache_dir=cache_dir, max_db_age_hours=168)
        result = check_db_freshness(cfg)
        assert result.passed is False
        assert "168" in result.detail  # threshold is stated, not just a pass/fail verdict

    def test_missing_metadata_fails_closed(self, tmp_path):
        cfg = GateConfig(image="img", trivy_cache_dir=str(tmp_path), max_db_age_hours=168)
        result = check_db_freshness(cfg)
        assert result.passed is False

    def test_no_cache_dir_configured_fails_closed(self):
        cfg = GateConfig(image="img")
        result = check_db_freshness(cfg)
        assert result.passed is False

    def test_malformed_metadata_fails_closed(self, tmp_path):
        db_dir = tmp_path / "db"
        db_dir.mkdir()
        (db_dir / "metadata.json").write_text("{not valid json", encoding="utf-8")
        cfg = GateConfig(image="img", trivy_cache_dir=str(tmp_path))
        result = check_db_freshness(cfg)
        assert result.passed is False


class TestVulnerabilityRescan:
    @patch("ingest_gate.checks.run_tool")
    def test_clean_scan_passes(self, mock_run_tool):
        mock_run_tool.return_value.ok = True
        mock_run_tool.return_value.tool_missing = False
        mock_run_tool.return_value.returncode = 0
        cfg = GateConfig(image="img", trivy_cache_dir="/db")
        result = check_vulnerability_rescan(cfg)
        assert result.passed is True

    @patch("ingest_gate.checks.run_tool")
    def test_vulnerabilities_found_fails_closed(self, mock_run_tool):
        mock_run_tool.return_value.ok = False
        mock_run_tool.return_value.tool_missing = False
        mock_run_tool.return_value.returncode = 1
        mock_run_tool.return_value.stdout = "CVE-2099-0001 CRITICAL"
        cfg = GateConfig(image="img", trivy_cache_dir="/db")
        result = check_vulnerability_rescan(cfg)
        assert result.passed is False

    @patch("ingest_gate.checks.run_tool")
    def test_tool_error_is_distinguished_from_a_vulnerability_verdict(self, mock_run_tool):
        mock_run_tool.return_value.ok = False
        mock_run_tool.return_value.tool_missing = False
        mock_run_tool.return_value.returncode = 2
        mock_run_tool.return_value.stderr = "unable to open db"
        cfg = GateConfig(image="img", trivy_cache_dir="/db")
        result = check_vulnerability_rescan(cfg)
        assert result.passed is False
        assert "not a vulnerability verdict" in result.detail

    def test_no_cache_dir_configured_fails_closed(self):
        cfg = GateConfig(image="img")
        result = check_vulnerability_rescan(cfg)
        assert result.passed is False


class TestAdmissionRecord:
    def test_admitted_requires_every_check_to_pass(self):
        record = AdmissionRecord(
            image="img",
            generated_at="2026-01-01T00:00:00+00:00",
            verifier_version="0.1.0",
            checks=[
                CheckResult(name="a", passed=True, detail=""),
                CheckResult(name="b", passed=True, detail=""),
            ],
        )
        assert record.admitted is True

    def test_a_single_failed_check_rejects_the_whole_image(self):
        record = AdmissionRecord(
            image="img",
            generated_at="2026-01-01T00:00:00+00:00",
            verifier_version="0.1.0",
            checks=[
                CheckResult(name="a", passed=True, detail=""),
                CheckResult(name="b", passed=False, detail="failed"),
            ],
        )
        assert record.admitted is False

    def test_to_dict_is_json_serializable(self):
        record = AdmissionRecord(
            image="img",
            generated_at="2026-01-01T00:00:00+00:00",
            verifier_version="0.1.0",
            checks=[CheckResult(name="a", passed=True, detail="", evidence={"x": 1})],
        )
        json.dumps(record.to_dict())  # must not raise


class TestRunGate:
    @patch("ingest_gate.gate.check_vulnerability_rescan")
    @patch("ingest_gate.gate.check_db_freshness")
    @patch("ingest_gate.gate.check_provenance_attestation")
    @patch("ingest_gate.gate.check_sbom_attestation")
    @patch("ingest_gate.gate.check_signature")
    def test_runs_every_check_even_when_the_first_one_fails(
        self, mock_sig, mock_sbom, mock_prov, mock_fresh, mock_scan
    ):
        mock_sig.return_value = CheckResult(name="signature", passed=False, detail="rejected")
        mock_sbom.return_value = CheckResult(name="sbom-attestation", passed=True, detail="")
        mock_prov.return_value = CheckResult(name="provenance-attestation", passed=True, detail="")
        mock_fresh.return_value = CheckResult(
            name="vulnerability-db-freshness", passed=True, detail=""
        )
        mock_scan.return_value = CheckResult(name="vulnerability-rescan", passed=True, detail="")

        record = run_gate(GateConfig(image="img@sha256:aaa"))

        assert len(record.checks) == 5  # every check ran, none skipped after the first failure
        assert record.admitted is False


class TestCli:
    """`gate.py`'s logic is covered above via mocks and the live smoke test
    (see README.md); these tests are specifically about the CLI wiring
    itself -- argument parsing, exit codes, --output -- which nothing else
    exercises.
    """

    def test_build_parser_applies_documented_defaults(self):
        args = build_parser().parse_args(["img@sha256:aaa"])
        assert args.image == "img@sha256:aaa"
        assert args.max_db_age_hours == 168.0
        assert args.severity == "CRITICAL,HIGH"
        assert args.offline_cosign is False

    @patch("ingest_gate.cli.run_gate")
    def test_main_returns_zero_and_prints_admitted_on_success(self, mock_run_gate, capsys):
        mock_run_gate.return_value = AdmissionRecord(
            image="img@sha256:aaa",
            generated_at="2026-01-01T00:00:00+00:00",
            verifier_version="0.1.0",
            checks=[CheckResult(name="signature", passed=True, detail="ok")],
        )
        exit_code = main(["img@sha256:aaa", "--public-key", "/keys/cosign.pub"])
        assert exit_code == 0
        assert "ADMITTED" in capsys.readouterr().err

    @patch("ingest_gate.cli.run_gate")
    def test_main_returns_one_and_prints_rejected_on_failure(self, mock_run_gate, capsys):
        mock_run_gate.return_value = AdmissionRecord(
            image="img@sha256:aaa",
            generated_at="2026-01-01T00:00:00+00:00",
            verifier_version="0.1.0",
            checks=[CheckResult(name="signature", passed=False, detail="rejected")],
        )
        exit_code = main(["img@sha256:aaa"])
        assert exit_code == 1
        stderr = capsys.readouterr().err
        assert "REJECTED" in stderr
        assert "[FAIL] signature: rejected" in stderr

    @patch("ingest_gate.cli.run_gate")
    def test_main_writes_the_admission_record_to_output_path(self, mock_run_gate, tmp_path):
        mock_run_gate.return_value = AdmissionRecord(
            image="img@sha256:aaa",
            generated_at="2026-01-01T00:00:00+00:00",
            verifier_version="0.1.0",
            checks=[CheckResult(name="signature", passed=True, detail="ok")],
        )
        output_path = tmp_path / "record.json"
        main(["img@sha256:aaa", "--output", str(output_path)])
        written = json.loads(output_path.read_text(encoding="utf-8"))
        assert written["admitted"] is True
        assert written["image"] == "img@sha256:aaa"
