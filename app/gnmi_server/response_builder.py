"""Build gNMI GetResponse messages from diagnostic reports."""

from __future__ import annotations

import json
import time

from app.gnmi_server.proto import gnmi_pb2


class DiagnosticResponseBuilder:
    """Converts DiagnosticReport into gNMI GetResponse with augmented leaves.

    The augmented leaves are encoded as JSON_IETF — the standard gNMI
    encoding for modeled data.  No protobuf-from-YANG compilation needed.
    """

    def build_get_response(
        self,
        path: gnmi_pb2.Path,
        report,
    ) -> gnmi_pb2.GetResponse:
        """Convert a DiagnosticReport into a gNMI GetResponse."""
        diag_json = self._report_to_augmented_json(report)

        response = gnmi_pb2.GetResponse()
        notification = response.notification.add()
        notification.timestamp = int(time.time() * 1_000_000_000)

        update = notification.update.add()
        _copy_path(update.path, path)
        encoded = json.dumps(diag_json).encode("utf-8")
        # Value (legacy, for gnmic 0.46 compatibility)
        update.value.value = encoded
        update.value.type = "JSON_IETF"
        # TypedValue (gNMI 0.4.0+ standard, field 3)
        # json_ietf_val is the IETF standard. gnmic 0.46 has a display
        # bug showing null — the data is correct (verified via Python client).
        update.val.json_ietf_val = encoded

        return response

    def build_error_response(
        self,
        path: gnmi_pb2.Path,
        error_message: str,
    ) -> gnmi_pb2.GetResponse:
        """Return a GetResponse with health-status: UNKNOWN."""
        diag_json = {
            "sonic-diag:diagnostic": {
                "state": {
                    "health-status": "UNKNOWN",
                    "diagnosis": f"Assessment failed: {error_message}",
                    "recommended-action": (
                        "Check gNMI connectivity to the target device "
                        "and verify the interface exists."
                    ),
                    "last-assessment": "",
                    "source-model": "none",
                }
            }
        }

        response = gnmi_pb2.GetResponse()
        notification = response.notification.add()
        notification.timestamp = int(time.time() * 1_000_000_000)

        update = notification.update.add()
        _copy_path(update.path, path)
        encoded_err = json.dumps(diag_json).encode("utf-8")
        update.value.value = encoded_err
        update.value.type = "JSON_IETF"
        update.val.json_ietf_val = encoded_err

        return response

    # ── Internal ───────────────────────────────────────────────────

    @staticmethod
    def _report_to_augmented_json(report) -> dict:
        """Map DiagnosticReport fields to the augmented YANG leaves."""
        health = report.overall_health

        diagnosis_parts: list[str] = []
        action_parts: list[str] = []

        # Sort findings by severity: HIGH first, then MEDIUM
        severity_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        sorted_findings = sorted(
            report.findings,
            key=lambda f: severity_order.get(f.severity, 99),
        )

        for finding in sorted_findings:
            diagnosis_parts.append(f"[{finding.rule_id}] {finding.title}")
            action_parts.append(finding.recommendation)

        diagnosis = (
            "; ".join(diagnosis_parts)
            if diagnosis_parts
            else "No issues detected."
        )
        recommended_action = (
            "; ".join(action_parts)
            if action_parts
            else "No action required."
        )

        return {
            "sonic-diag:diagnostic": {
                "state": {
                    "health-status": health,
                    "diagnosis": diagnosis,
                    "recommended-action": recommended_action,
                    "last-assessment": report.generated_at,
                    "source-model": report.source_model,
                }
            }
        }


# ── Helpers ────────────────────────────────────────────────────────

def _copy_path(dst: gnmi_pb2.Path, src: gnmi_pb2.Path) -> None:
    """Manually copy path elements (CopyFrom may fail with proto mismatches)."""
    dst.origin = src.origin
    dst.target = src.target
    dst.element.extend(src.element)
    for elem in src.elem:
        dst_elem = dst.elem.add()
        dst_elem.name = elem.name
        dst_elem.key.update(elem.key)
