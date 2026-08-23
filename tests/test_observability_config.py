"""Guard tests: every metric referenced in the Grafana dashboard and the
Prometheus alert rules must be a metric app.py actually registers.

This is exactly the bug class that let a whole "AI Performance (Gemini)"
dashboard row survive for months after the Gemini integration was removed,
silently rendering "No Data" -- see docs/AIRGAP_FRAMEWORK.md and the
project's git history. Nothing else in this test suite would have caught
that; this test would fail CI on the next such drift instead of waiting for
someone to notice an empty panel in Grafana.

Checked against each metric's "# TYPE <name> <type>" comment line, which
prometheus_client emits at registration for every metric regardless of
whether it has recorded a sample yet. Checking sample lines instead would
make the result depend on which other tests happened to run first in the
same pytest session (labeled Counters/Histograms only emit sample lines
after at least one observation) -- not a property a guard test should
depend on.
"""

import json
import os
import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ACCESS_KEY", "")

import app  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_PATH = (
    REPO_ROOT / "monitoring" / "grafana" / "provisioning" / "dashboards" / "airgap_dashboard.json"
)
ALERTS_PATH = REPO_ROOT / "monitoring" / "alerts.yml"

_METRIC_NAME_RE = re.compile(r"\bairgap_[a-zA-Z_]*\b")
_HISTOGRAM_SUFFIX_RE = re.compile(r"(_bucket|_sum|_count)$")


@pytest.fixture
def client():
    with TestClient(app.fastapi_app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def registered_metric_names(client):
    body = client.get("/metrics").text
    return {line.split()[2] for line in body.splitlines() if line.startswith("# TYPE ")}


def _referenced_metric_base_names(text: str) -> set[str]:
    return {_HISTOGRAM_SUFFIX_RE.sub("", name) for name in _METRIC_NAME_RE.findall(text)}


class TestDashboardMetricsExist:
    def test_dashboard_json_is_valid(self):
        json.loads(DASHBOARD_PATH.read_text(encoding="utf-8"))

    def test_every_referenced_metric_is_registered(self, registered_metric_names):
        referenced = _referenced_metric_base_names(DASHBOARD_PATH.read_text(encoding="utf-8"))
        missing = referenced - registered_metric_names
        assert (
            not missing
        ), f"dashboard references metrics app.py never registers: {sorted(missing)}"


class TestAlertMetricsExist:
    def test_alerts_yaml_is_valid(self):
        yaml.safe_load(ALERTS_PATH.read_text(encoding="utf-8"))

    def test_every_referenced_metric_is_registered(self, registered_metric_names):
        referenced = _referenced_metric_base_names(ALERTS_PATH.read_text(encoding="utf-8"))
        missing = referenced - registered_metric_names
        assert (
            not missing
        ), f"alerts.yml references metrics app.py never registers: {sorted(missing)}"
