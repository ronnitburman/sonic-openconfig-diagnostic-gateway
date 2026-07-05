"""Unit tests for gNMI response builder."""

import json

from app.gnmi_server.proto import gnmi_pb2
from app.gnmi_server.response_builder import DiagnosticResponseBuilder
from app.models import (
    DiagnosticReport,
    DiagnosticFinding,
    InterfaceSnapshot,
)


def _make_path() -> gnmi_pb2.Path:
    path = gnmi_pb2.Path()
    elem = path.elem.add()
    elem.name = "interface"
    elem.key["name"] = "Eth0"
    diag = path.elem.add()
    diag.name = "sonic-diag:diagnostic"
    return path


class TestBuildGetResponse:

    def test_healthy_report_produces_healthy_json(self):
        builder = DiagnosticResponseBuilder()
        report = DiagnosticReport(
            report_id="r1",
            device_id="dev1",
            interface="Eth0",
            overall_health="HEALTHY",
            source_model="openconfig-interfaces",
            observed=InterfaceSnapshot(
                name="Eth0",
                admin_status="UP",
                oper_status="UP",
                source_model="openconfig-interfaces",
            ),
            findings=[],
            generated_at="2026-07-01T12:00:00Z",
        )

        response = builder.build_get_response(_make_path(), report)

        assert len(response.notification) == 1
        assert len(response.notification[0].update) == 1

        update = response.notification[0].update[0]
        data = json.loads(update.val.json_ietf_val)
        state = data["sonic-diag:diagnostic"]["state"]

        assert state["health-status"] == "HEALTHY"
        assert state["diagnosis"] == "No issues detected."
        assert state["recommended-action"] == "No action required."
        assert state["last-assessment"] == "2026-07-01T12:00:00Z"
        assert state["source-model"] == "openconfig-interfaces"

    def test_degraded_report_includes_findings(self):
        builder = DiagnosticResponseBuilder()
        report = DiagnosticReport(
            report_id="r2",
            device_id="dev1",
            interface="Eth0",
            overall_health="DEGRADED",
            source_model="openconfig-interfaces",
            observed=InterfaceSnapshot(
                name="Eth0",
                admin_status="UP",
                oper_status="DOWN",
                source_model="openconfig-interfaces",
            ),
            findings=[
                DiagnosticFinding(
                    rule_id="LINK-001",
                    severity="HIGH",
                    title="Interface admin up but oper down",
                    evidence={"admin_status": "UP", "oper_status": "DOWN"},
                    recommendation="Check far-end interface.",
                ),
                DiagnosticFinding(
                    rule_id="COUNTER-001",
                    severity="MEDIUM",
                    title="Input errors detected",
                    evidence={"in_errors": 42},
                    recommendation="Check cable quality.",
                ),
            ],
            generated_at="2026-07-01T12:00:00Z",
        )

        response = builder.build_get_response(_make_path(), report)
        data = json.loads(response.notification[0].update[0].val.json_ietf_val)
        state = data["sonic-diag:diagnostic"]["state"]

        assert state["health-status"] == "DEGRADED"
        # HIGH severity finding comes first
        assert "[LINK-001]" in state["diagnosis"]
        assert "[COUNTER-001]" in state["diagnosis"]
        assert "far-end" in state["recommended-action"]
        assert "cable" in state["recommended-action"]

    def test_error_response_returns_unknown(self):
        builder = DiagnosticResponseBuilder()
        response = builder.build_error_response(
            _make_path(),
            "Device unreachable via gNMI",
        )

        data = json.loads(response.notification[0].update[0].val.json_ietf_val)
        state = data["sonic-diag:diagnostic"]["state"]

        assert state["health-status"] == "UNKNOWN"
        assert "Device unreachable" in state["diagnosis"]
        assert state["source-model"] == "none"

    def test_response_echoes_path(self):
        builder = DiagnosticResponseBuilder()
        path = _make_path()
        report = DiagnosticReport(
            report_id="r3",
            device_id="dev2",
            interface="Eth0",
            overall_health="HEALTHY",
            source_model="openconfig-interfaces",
            observed=InterfaceSnapshot(
                name="Eth0",
                admin_status="UP",
                oper_status="UP",
                source_model="openconfig-interfaces",
            ),
            findings=[],
            generated_at="2026-07-01T12:00:00Z",
        )

        response = builder.build_get_response(path, report)
        update = response.notification[0].update[0]
        assert update.path == path
