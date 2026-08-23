# Kubernetes manifests

This directory is the air-gapped delivery path for Secure-AirGap-AI, alongside
(not replacing) the Docker Compose stack at the repo root. Compose remains the
simplest way to run this locally with the bundled Prometheus/Grafana; these
manifests are for deploying the app itself into a Kubernetes cluster — the
shape almost every real air-gapped/classified environment actually uses (see
`docs/AIRGAP_FRAMEWORK.md`).

## What's here

| File | Purpose |
|---|---|
| `namespace.yaml` | Dedicated namespace, labeled for the built-in `restricted` Pod Security Admission level. |
| `configmap.yaml` | Non-secret runtime config (rate limit, log level, allowed origins, etc.). |
| `secret.example.yaml` | **Template only.** Documents how to create the optional `APP_ACCESS_KEY` Secret. Not applied by `kustomization.yaml` — see below. |
| `deployment.yaml` | The app, with every Compose-level hardening control translated to its Kubernetes equivalent (see table below) plus two K8s-native additions Compose has no equivalent for. |
| `service.yaml` | `ClusterIP` only — matches Compose's `127.0.0.1`-only port publishing. Front it with an Ingress/Gateway deliberately if external access is needed. |
| `networkpolicy.yaml` | Default-deny, then an explicit allow list. See "Why the NetworkPolicy matters" below. |
| `kustomization.yaml` | `kubectl apply -k k8s/` (or point Zarf at it — see repo-root `zarf.yaml`). |

## Compose → Kubernetes hardening translation

| Compose control | Kubernetes equivalent |
|---|---|
| `read_only: true` | `securityContext.readOnlyRootFilesystem: true` |
| `tmpfs: /tmp:noexec,nosuid,size=64m` | `emptyDir{medium: Memory, sizeLimit: 64Mi}` volume at `/tmp` |
| `security_opt: no-new-privileges:true` | `securityContext.allowPrivilegeEscalation: false` |
| `cap_drop: ALL` | `securityContext.capabilities.drop: ["ALL"]` |
| non-root uid `10001` (Dockerfile) | `securityContext.runAsNonRoot/runAsUser/runAsGroup: 10001` |
| `127.0.0.1`-only port publishing | `Service.spec.type: ClusterIP` (no external exposure by default) |
| Docker `HEALTHCHECK` | `startupProbe` / `livenessProbe` / `readinessProbe` against `/api/v1/health` |

Two controls below have **no Compose equivalent** — they're only expressible
in Kubernetes, and both come directly from the [NSA/CISA Kubernetes Hardening
Guide](https://media.defense.gov/2022/Aug/29/2003066362/-1/-1/0/CTR_KUBERNETES_HARDENING_GUIDANCE_1.2_20220829.PDF):

- `seccompProfile: {type: RuntimeDefault}` — restricts the container's
  syscall surface at the kernel level.
- The `NetworkPolicy` pair in `networkpolicy.yaml` — see next section.

## Why the NetworkPolicy matters

Because the MediaPipe recognition engine is now vendored (`static/mediapipe/`
— see the repo README and `tests/test_app.py::TestVendoredRecognitionEngine`),
this app has **no external dependency to call at runtime**. That makes
"zero network egress" an enforceable fact here, not just a claim: the
NetworkPolicy denies all Pod egress except DNS. If a future change tries to
add an outbound call — a real AI API, a telemetry exporter, anything — it
will fail closed against this policy instead of silently succeeding, which
is exactly the kind of regression a policy should catch instead of a doc.

## Deliberately out of scope

- **No in-cluster Prometheus/Grafana.** The Deployment and Service carry
  `prometheus.io/scrape` annotations so a cluster's existing Prometheus
  Operator / kube-prometheus-stack picks the app up automatically. Building
  and hardening a full monitoring stack as K8s manifests is a much bigger
  undertaking than this project's DevSecOps platform intends to own; the
  Compose path is the deliberately self-contained local alternative.
- **No Helm chart.** Six small manifests don't need one yet; if this grows
  (multiple environments, templated values), that's the natural next step.
- **No Ingress/TLS.** Left to whoever operates the cluster, since it's
  environment-specific (ingress class, cert issuer, hostname) in a way
  nothing else here is.

## Deploying

```bash
# Directly:
kubectl apply -k k8s/

# Or as an air-gap-portable Zarf package (see repo-root zarf.yaml):
zarf package create . --confirm
zarf package deploy zarf-package-secure-airgap-ai-*.tar.zst --confirm
```

Create the optional access-key Secret (see `secret.example.yaml`) before or
after applying — the Deployment mounts it as `optional: true`, so the app
runs with the access gate off until the Secret exists, then picks it up on
the next Pod restart.
