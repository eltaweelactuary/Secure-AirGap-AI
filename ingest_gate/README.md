# ingest_gate

High-side admission control for artifacts crossing an air gap. Standalone by
design — it does not import `app.py` and has no dependency on the sign
language demo. It exists to answer one question before an image is deployed:
*should this specific artifact, right now, be trusted?*

## What it checks

| Check | What it verifies | Fails closed when... |
|---|---|---|
| `signature` | The image carries a valid cosign signature from the expected identity | no signature, wrong key/identity, or cosign isn't installed |
| `sbom-attestation` | A signed SPDX SBOM attestation is attached | missing, unsigned, or wrong identity |
| `provenance-attestation` | A signed SLSA provenance attestation is attached, signed by the SLSA generator | missing, unsigned, or not signed by the generator |
| `vulnerability-db-freshness` | The transported Trivy DB was updated recently enough to be worth trusting | metadata missing/unparseable, or older than `--max-db-age-hours` |
| `vulnerability-rescan` | An independent Trivy scan against the *transported* DB finds no fixable CRITICAL/HIGH | any fixable finding at the configured severity |

All five are hard gates — see `models.py`. Every check runs regardless of
whether an earlier one failed, so a rejected image still produces a complete
admission record: what passed, what didn't, and why, not just the first
failure.

## Why a separate freshness check

A vulnerability rescan against a stale database can report a clean image
while silently missing every CVE published since the database was last
refreshed — the scan still exits 0, there's no error, nothing looks wrong.
That's arguably worse than not scanning at all, because it produces false
confidence. `vulnerability-db-freshness` makes that failure mode loud: it
reads the transported Trivy cache's own `db/metadata.json` and rejects the
admission if the DB is older than the threshold, before the rescan result is
even trusted.

## Keyless vs. key-based verification — a real air-gap tension

CI (see the repo-root `.github/workflows/main.yml`) signs with cosign's
**keyless** flow: a short-lived Fulcio certificate tied to the GitHub Actions
OIDC identity, logged to the public Rekor transparency log. That's the
right choice for the low side, where there's a live network.

The high side is a different story. Keyless *verification* wants to check
Rekor — by default that's a live lookup. An enclave with no path to the
public Rekor instance either needs `cosign verify --offline` against an
embedded/exported bundle, or needs to fall back to `--public-key`
verification against a key distributed out-of-band (physical media, a
pre-shared internal PKI). This tool supports both — `--identity-regexp` +
`--oidc-issuer` (+ optional `--offline-cosign`) for keyless, or
`--public-key` for key-based — because a real ingest gate has to work
without assuming the high side can reach the public internet at verify time.
Pick whichever matches how your enclave actually receives artifacts.

## Usage

```bash
python -m ingest_gate ghcr.io/OWNER/secure-airgap-ai@sha256:<digest> \
  --identity-regexp 'https://github.com/OWNER/secure-airgap-ai/.github/workflows/main.yml@refs/heads/main' \
  --oidc-issuer https://token.actions.githubusercontent.com \
  --trivy-cache-dir /transported/trivy-cache \
  --max-db-age-hours 168 \
  --output admission-record.json
```

### Two signer identities, not one

The image signature and the SBOM attestation are signed by **this
repository's** workflow. The SLSA provenance is not — `slsa-github-generator`
runs the container generator as an isolated reusable workflow (that isolation
is precisely what makes the provenance non-forgeable), so Fulcio issues that
certificate to the **generator's** identity instead.

Verifying all three with a single identity therefore rejects every artifact
the pipeline produces. `--identity-regexp` covers the first two; the
provenance identity defaults to the generator's published pattern and is
overridable with `--provenance-identity-regexp` only if you generate
provenance some other way.

Do **not** "fix" a failing provenance check by widening `--identity-regexp`.
That one flag also feeds `check_signature`, so widening it would make the
gate accept a keyless signature from any workflow in any GitHub repository —
turning the tool's first and most important check into a no-op.

Exit code `0` means admitted; `1` means rejected. The full JSON admission
record is always printed to stdout (and written to `--output` if given);
per-check PASS/FAIL lines go to stderr.

## Testing

`tests/test_ingest_gate.py` mocks the subprocess boundary (`run_tool`), so
the suite verifies the gate's own decision logic — argument construction,
pass/fail interpretation, freshness math, admission aggregation — without
needing cosign or trivy installed. That's deliberate: CI runners and
contributors' machines shouldn't need every external tool just to test this
package's own logic.

That suite alone isn't enough to trust a tool that shells out to two
security-critical binaries, so it was also live-tested end to end against
real cosign and trivy: a genuinely signed image (correct key passes, wrong
key and unsigned references both fail closed with clear errors), a real
downloaded Trivy DB (fresh passes, an artificially strict threshold fails,
a real rescan against the locally built image found zero fixable
CRITICAL/HIGH), and a real attest/verify-attestation round trip (matching
predicate type passes, mismatched type fails closed). That live pass is
also what caught a real bug: `subprocess.run(..., text=True)` without an
explicit `encoding=` decodes with the platform's default codepage --
`cp1252` on Windows -- which raised `UnicodeDecodeError` on Trivy's
progress-bar output. Fixed in `runner.py` by passing `encoding="utf-8",
errors="replace"` explicitly. The mocked unit tests could not have caught
this; only running the real binary did.
