"""The ingest gate: high-side admission control for artifacts crossing an air gap.

Verifies an image's signature, SBOM attestation, and SLSA provenance, then
independently rescans it against a locally transported vulnerability database
before admitting it. Standalone by design (see README.md) — it does not import
from or depend on Secure-AirGap-AI's own app.py.
"""

__version__ = "0.1.0"
