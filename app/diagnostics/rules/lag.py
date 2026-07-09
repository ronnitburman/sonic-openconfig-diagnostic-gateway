"""LAG-001, LAG-002, LAG-003 — Link Aggregation Group health checks."""

from app.diagnostics.rules.base import DiagnosticRule
from app.models import InterfaceSnapshot, InterfaceExpectation, DiagnosticFinding


class LagMemberDownRule(DiagnosticRule):
    """Detects LAG member interfaces that are admin-up but operationally down.

    Only evaluates interfaces that belong to an aggregate group.
    When a LAG member loses link, the aggregate continues forwarding on
    remaining members — but capacity is reduced and the failure should
    be investigated.
    """

    rule_id = "LAG-001"
    severity = "HIGH"
    title = "LAG member administratively up but operationally down"

    _DOWN_STATES = {"DOWN", "LOWER_LAYER_DOWN"}

    def evaluate(
        self,
        snapshot: InterfaceSnapshot,
        expected: InterfaceExpectation,  # noqa: ARG002
    ) -> DiagnosticFinding | None:
        # Only applies to interfaces that are part of a LAG
        if not snapshot.aggregate_id:
            return None

        admin_up = snapshot.admin_status == "UP" or snapshot.enabled is True
        oper_down = (
            snapshot.oper_status in self._DOWN_STATES
            or snapshot.oper_status is None
        )

        if admin_up and oper_down:
            return self._finding({
                "admin_status": snapshot.admin_status,
                "oper_status": snapshot.oper_status,
                "interface": snapshot.name,
                "aggregate_id": snapshot.aggregate_id,
            })
        return None

    def recommendation(self) -> str:
        return (
            "A LAG member interface is administratively enabled but has no "
            "link. The aggregate group continues forwarding on remaining "
            "members, but overall capacity is reduced. Check the far-end "
            "interface state, cable connection, and peer device. Verify "
            "that LACP (if used) is configured consistently on both ends. "
            "If the member is intentionally removed from service, consider "
            "administratively disabling it or removing it from the aggregate."
        )


class LagMemberSpeedMismatchRule(DiagnosticRule):
    """Flags LAG members whose speed differs from the expected aggregate speed.

    Mismatched speeds within a LAG can cause unequal load balancing and
    unpredictable forwarding behaviour.  Some platforms reject members
    with different speeds outright.
    """

    rule_id = "LAG-002"
    severity = "MEDIUM"
    title = "LAG member speed differs from expected aggregate speed"

    def evaluate(
        self,
        snapshot: InterfaceSnapshot,
        expected: InterfaceExpectation,
    ) -> DiagnosticFinding | None:
        # Only applies to LAG members
        if not snapshot.aggregate_id:
            return None
        if expected.speed_mbps is None:
            return None
        if snapshot.speed_mbps is None:
            return None

        if snapshot.speed_mbps != expected.speed_mbps:
            return self._finding({
                "interface": snapshot.name,
                "aggregate_id": snapshot.aggregate_id,
                "expected_speed_mbps": expected.speed_mbps,
                "observed_speed_mbps": snapshot.speed_mbps,
                "difference_mbps": expected.speed_mbps - snapshot.speed_mbps,
            })
        return None

    def recommendation(self) -> str:
        return (
            "A LAG member interface speed does not match the expected "
            "aggregate speed. Mismatched member speeds cause unequal hash "
            "distribution and may lead to packet reordering or dropped "
            "traffic. On many platforms, ports with different speeds cannot "
            "be bundled. Verify the member interface speed configuration "
            "and ensure all members operate at the same speed."
        )


class LagMemberErrorRule(DiagnosticRule):
    """Flags LAG members with non-zero error counters.

    Errors on a LAG member may indicate a failing transceiver, bad cable,
    or physical-layer problem.  While the aggregate continues forwarding,
    degraded member quality should be addressed.
    """

    rule_id = "LAG-003"
    severity = "MEDIUM"
    title = "LAG member has recorded traffic errors"

    _HIGH_THRESHOLD = 1000

    def evaluate(
        self,
        snapshot: InterfaceSnapshot,
        expected: InterfaceExpectation,  # noqa: ARG002
    ) -> DiagnosticFinding | None:
        if not snapshot.aggregate_id:
            return None

        in_err = snapshot.in_errors or 0
        out_err = snapshot.out_errors or 0
        in_disc = snapshot.in_discards or 0
        out_disc = snapshot.out_discards or 0

        if in_err == 0 and out_err == 0 and in_disc == 0 and out_disc == 0:
            return None

        total_errors = in_err + out_err
        sev = "HIGH" if total_errors >= self._HIGH_THRESHOLD else self.severity

        return self._finding(
            evidence={
                "interface": snapshot.name,
                "aggregate_id": snapshot.aggregate_id,
                "in_errors": snapshot.in_errors,
                "out_errors": snapshot.out_errors,
                "in_discards": snapshot.in_discards,
                "out_discards": snapshot.out_discards,
            },
            severity=sev,
        )

    def recommendation(self) -> str:
        return (
            "A LAG member interface shows error counters. While the "
            "aggregate continues to forward traffic on healthy members, "
            "this member may be experiencing physical-layer degradation. "
            "Inspect the transceiver, clean fibre connections, replace "
            "suspect cables, and verify error trends over time. Consider "
            "removing the member from the aggregate if errors persist."
        )
