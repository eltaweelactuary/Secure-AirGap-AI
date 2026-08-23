# A Reference Framework for Air-Gapped AI/DevSecOps Delivery

**What this is:** Secure-AirGap-AI is a small, working sign-language assistant.
It is also, deliberately, a reference implementation of a general answer to a
harder question: *how should an AI-carrying workload be built, delivered, and
verified across a security boundary that has no return path for a live
network check?* This document is that answer, with each claim pointed at the
line of code, config, or test that makes it true today — not at a roadmap.

Read this alongside [`README.md`](../README.md) (what the app does),
[`k8s/README.md`](../k8s/README.md) (the Kubernetes/Zarf delivery path), and
[`ingest_gate/README.md`](../ingest_gate/README.md) (the high-side verifier).
This document is the "why" that connects them.

---

## 1. The problem, stated precisely

An air gap does not remove attack surface. It relocates all of it into one
place: **whatever gets carried across.** Stuxnet did not defeat an air gap by
breaking it open remotely — it rode in on infected USB media that someone
authorized to cross the boundary carried in. The gap held. The *supply chain
crossing it* did not.

This reframes the design problem. "Air-gapped AI system" is not a deployment
target, it's a constraint on every stage of delivery: source, build, package,
transport, and — the stage the research behind this document found most
neglected — **staleness**. A vulnerability scanner running against a database
that hasn't been refreshed in three months will report a clean image with
total confidence and zero indication that anything is wrong. That failure
mode is *specific to disconnected environments*, where nothing forces the
database to update, and it does not show up in any of the standard
supply-chain security literature written with a connected CI/CD pipeline in
mind.

## 2. Threat model: mapped to the literature, not invented

Ladisa et al.'s ["SoK: Taxonomy of Attacks on Open-Source Software Supply
Chains"](https://oaklandsok.github.io/papers/ladisa2023.pdf) (IEEE S&P 2023)
catalogs 107 attack vectors across three stages — compromising the source,
compromising the build, and distributing a malicious package — validated
against 94 real incidents. This project's controls map onto that taxonomy
directly:

| Taxonomy stage | Attack this project defends against | Control | Where |
|---|---|---|---|
| Source | Malicious/compromised dependency merged upstream | SBOM generated at build time, independently rescanned at ingest time | `sbom` job in [`main.yml`](../.github/workflows/main.yml); `check_sbom_attestation` in [`ingest_gate/checks.py`](../ingest_gate/checks.py) |
| Build | Compromised build system produces a tampered artifact without the pipeline's knowledge | SLSA build-L3 provenance from an isolated reusable workflow, not a same-job attestation | `provenance` job in `main.yml`, using [`slsa-framework/slsa-github-generator`](https://github.com/slsa-framework/slsa-github-generator) |
| Build | CI publishes an artifact different from what was scanned | Build once; `scan`/`sbom`/`publish` all operate on the identical tarball, never a rebuild | `LOCAL_IMAGE` tag + `docker load` pattern in `main.yml` — see §5 |
| Distribution | Tampered or unsigned artifact substituted in transit / at rest in an internal registry | Cosign keyless signature, independently re-verified at ingest with either keyless or offline key-based verification | `sign-and-attest` job in `main.yml`; `check_signature` in `ingest_gate/checks.py` |
| Distribution (air-gap-specific) | A stale vulnerability database silently produces false-clean scan results after transport | Explicit DB-freshness gate, independent of and prerequisite to the rescan result | `check_db_freshness` in `ingest_gate/checks.py` |

The last row is the one not in Ladisa et al., or in most supply-chain
literature generally — because it's a failure mode specific to disconnected
verification, where there's no live feed to notice a scanner has gone stale.
It gets a first-class, independently-tested check rather than being folded
silently into the vulnerability scan.

## 3. Architecture: what actually runs where

```text
LOW SIDE (github.com, connected)                    HIGH SIDE (the enclave)
──────────────────────────────                      ─────────────────────────
lint → sast → test                                   kubectl apply -k k8s/
   ↓                                                  (or: zarf package deploy)
build (ONE build; tarball artifact)                       │
   ├──→ sbom (syft, SPDX)                                 ▼
   └──→ scan (Trivy, CRITICAL/HIGH gate)              secure-airgap-ai Pod
   ↓         (same tarball as build, not rebuilt)       ├─ default-deny NetworkPolicy
publish (load + push that exact tarball)                │  (egress: DNS only —
   ↓                                                     │   the vendored engine has
provenance (SLSA build L3,                               │   nothing else to call)
   isolated reusable workflow)                           ├─ airgap_build_timestamp_seconds
   ↓                                                     │  (freshness signal)
sign-and-attest (cosign keyless + Rekor,                 └─ airgap_vendored_engine_
   SBOM attestation)                                        assets_missing
   ↓
   │  ┌───────────────────────────────────────┐
   └─▶│ ingest_gate (run wherever the boundary │
       │ is actually crossed — see below):     │──────▶  admitted / rejected,
       │  1. signature (keyless or offline key) │        full JSON evidence
       │  2. SBOM attestation                   │        record either way
       │  3. SLSA provenance attestation        │
       │  4. transported-DB freshness           │
       │  5. independent Trivy rescan           │
       └───────────────────────────────────────┘
```

The gesture-recognition engine itself is the smallest, most concrete instance
of this whole philosophy: MediaPipe's JS runtime, WASM binary, and model
weights are vendored into `static/mediapipe/` and served by the app's own
backend (see `README.md`, "Honest architecture"), rather than fetched from a
CDN at page-load. That single change is what makes the `NetworkPolicy` in
`k8s/networkpolicy.yaml` an enforceable **deny-all-egress-except-DNS** rule
instead of an aspirational one — there is genuinely nothing left for this
Pod to call out to.

## 4. Why keyless signing on the low side, key-based verification on the high side

CI signs with cosign's keyless flow: a short-lived Fulcio certificate bound
to the GitHub Actions OIDC identity, logged to the public Rekor transparency
log. That's correct for the low side, which has a live network path to
Sigstore's public infrastructure.

It is very likely *wrong* for the high side. Keyless *verification* wants to
check Rekor, which by default means a live network call an enclave may not
be able to make. `ingest_gate` supports both keyless verification (with
`--offline-cosign` for an embedded/exported Rekor bundle) and `--public-key`
verification against a key distributed out-of-band — because assuming the
verifier has the same connectivity as the signer is exactly the kind of
assumption that breaks the first time this framework meets a genuinely
disconnected environment. See
[`ingest_gate/README.md`](../ingest_gate/README.md), "Keyless vs. key-based
verification," for the full reasoning — that section was written after
*building* the tool and hitting this tension directly, not before.

## 5. The build-once fix, and why it matters more than it looks

Before this work, the CI pipeline built the runtime image twice: once to
scan it, once — separately, in the `publish` job — to push it. Nothing
guaranteed those were the same bits. The base image (`python:3.11-slim`) is
mutable, and the Dockerfile runs `apt-get upgrade -y`; a rebuild minutes
later can legitimately pull different package versions. A judge, operator,
or `ingest_gate` invocation trusting "this image passed Trivy" would have
been trusting an image that was never actually scanned.

This is fixed structurally, not procedurally: `build` produces one tarball
artifact; `scan`, `sbom`, and `publish` all `docker load` that exact tarball.
`publish` pushes it under every computed tag rather than rebuilding. The
digest that provenance and signing attach to is the digest of the artifact
Trivy and syft actually inspected — provably, because there is no second
build step in the path between them. See the `publish` job in
[`main.yml`](../.github/workflows/main.yml) and its inline comment for the
mechanics.

## 6. Control-to-practice mapping

| Control | NIST SP 800-161r1 / SSDF practice | SLSA contribution |
|---|---|---|
| SBOM generated per build (syft, SPDX) | PW.4.1 (maintain provenance/dependency inventory) | Requirement for SLSA L2+ |
| Cosign keyless signature on every published image | PS.2.1 (make provenance available), PS.3.2 (verify signatures) | SLSA L2 (signed provenance) |
| SLSA build-L3 provenance via isolated reusable workflow | PO.5.2, PS.3.1 | Directly satisfies Build L3's "non-forgeable provenance" requirement |
| Build once; scan/sbom/publish share one artifact | PW.4.4 (verify the released artifact matches what was built/tested) | Prerequisite for any SLSA level to mean anything |
| Trivy CRITICAL/HIGH gate, fixable-only, on every push | RV.1.1, RV.1.2 (identify and remediate vulnerabilities) | — |
| `ingest_gate` independent re-verification at the boundary | SR.3.1, SR.3.2 (verify third-party components before use) | Extends verification past CI's trust boundary |
| Transported-DB freshness check as a hard gate | Not directly mapped — this is the air-gap-specific gap identified in §1 | — |
| Default-deny `NetworkPolicy`, egress limited to DNS | SC-7 (NIST 800-53, boundary protection) | — |
| Non-root, read-only rootfs, dropped capabilities, `seccompProfile: RuntimeDefault` | CM.2 (secure configuration) | — |
| `airgap_build_timestamp_seconds` / staleness alert | Not directly mapped — operationalizes §1's staleness concern as a runtime signal, not just a build-time gate | — |

## 7. Honest limitations

In the spirit of this project's existing DORA section (`README.md`) — state
what's real, don't invent what isn't:

- **SLSA level claimed: Build L3, for the container image only.** Source-level
  requirements (two-person review, branch protection enforcement) are
  GitHub-repository settings outside this codebase and are not verified by
  anything in this document's control table.
- **No reproducible-build verification.** The pipeline proves the *published*
  artifact matches the *scanned* one (§5). It does not prove an independent
  party rebuilding from the same source would produce a bit-identical image
  — that would require a hermetic, pinned-toolchain build and an external
  verifier rebuilding it, neither of which exists here yet. See ["Reproducible
  Builds: Increasing the Integrity of Software Supply
  Chains"](https://arxiv.org/pdf/2104.06020) for what that would take.
- **Dependencies are pinned by exact version, not by hash.** `requirements.txt`
  uses `==`, which stops version drift but not a same-version substitution
  at the package registry. `pip install --require-hashes` would close this
  gap and is a reasonable next step.
- **No key ceremony.** `ingest_gate --public-key` assumes a public key
  already exists on the high side through some out-of-band channel. This
  framework does not specify how that key was generated, how many people
  hold the corresponding private key, or how it's rotated — that's an
  organizational decision, not a technical one, and pretending otherwise
  would be exactly the kind of overclaim this project elsewhere tries hard
  to avoid.
- **`ingest_gate` was live-tested against real cosign and Trivy, not just
  mocked.** That test also found and fixed a real bug (a Windows codepage
  encoding crash — see `ingest_gate/README.md`, "Testing"). It was not,
  however, tested against a real air-gapped enclave, a real data diode, or
  at any scale beyond a single artifact. Treat it as a working reference
  implementation of the *pattern*, not as hardened, field-proven software.
- **No reverse path.** Nothing in this repository moves evidence, logs, or
  drift signals back out of a deployed enclave. That's a deliberate,
  unresolved design question — see §8.

## 8. Open design question: the reverse path

Every control above concerns getting an artifact *in*. Almost nothing here
addresses getting evidence — an `ingest_gate` admission record, a drift
signal, an incident log — back *out*, and that's a real gap, not an
oversight. Two honest options, with different tradeoffs:

1. **Nothing ever leaves.** Maximal isolation; the enclave is genuinely
   air-gapped in both directions. Cost: no operator outside the enclave ever
   learns the deployed system has drifted, degraded, or been compromised,
   until someone physically goes and looks.
2. **Signed evidence bundles, reviewed before they cross back out.** A human
   (or an automated policy, itself auditable) approves what leaves. Cost:
   there is now an outbound channel, which is itself something to secure —
   exactly the kind of thing [data diodes / unidirectional
   gateways](https://en.wikipedia.org/wiki/Unidirectional_network) exist to
   constrain, typically paired with a return path that carries signed,
   size-bounded evidence and nothing else.

This project takes no position on which is correct — it depends entirely on
the enclave's actual threat model and mission, which is an organizational
question this framework cannot answer for you. What it does argue is that
the choice should be **explicit and documented**, not a default that nobody
decided on purpose.

## References

Government/reference architecture: [DoD Enterprise DevSecOps Reference
Design](https://dodcio.defense.gov/Portals/0/Documents/Library/DoDRefDesignCloudGithub.pdf) ·
[Iron Bank](https://docs-ironbank.dso.mil/overview/) ·
[NSA/CISA Kubernetes Hardening
Guide](https://media.defense.gov/2022/Aug/29/2003066362/-1/-1/0/CTR_KUBERNETES_HARDENING_GUIDANCE_1.2_20220829.PDF)

Supply-chain security research: [Ladisa et al., "SoK: Taxonomy of Attacks on
Open-Source Software Supply
Chains"](https://oaklandsok.github.io/papers/ladisa2023.pdf) (IEEE S&P 2023) ·
["Reproducible Builds: Increasing the Integrity of Software Supply
Chains"](https://arxiv.org/pdf/2104.06020) ·
["Analyzing Challenges in Deployment of the SLSA
Framework"](https://arxiv.org/abs/2409.05014)

Tooling: [SLSA](https://slsa.dev) ·
[slsa-github-generator](https://github.com/slsa-framework/slsa-github-generator) ·
[Sigstore/cosign](https://docs.sigstore.dev/) ·
[Zarf](https://zarf.dev) · [Trivy](https://trivy.dev)

Air-gap threat model: Mordechai Guri et al., [air-gap covert-channel
research corpus](https://cyber.bgu.ac.il/) (Ben-Gurion University) — the
reminder that an air gap is a control, not a guarantee, which is the premise
this entire document starts from.

Standards: [NIST SP 800-161r1](https://csrc.nist.gov/pubs/sp/800/161/r1/final)
(C-SCRM) · [NIST SSDF (SP
800-218)](https://www.nist.gov/itl/executive-order-14028-improving-nations-cybersecurity/software-supply-chain-security-guidance-20)
