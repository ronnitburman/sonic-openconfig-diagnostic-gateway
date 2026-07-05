"""Integration tests for the gNMI diagnostic server."""

import json
import threading
from concurrent import futures

import grpc
import pytest

from app.gnmi_server.proto import gnmi_pb2, gnmi_pb2_grpc
from app.gnmi_server.server import GnmiServicer


def _make_path(interface_name: str) -> gnmi_pb2.Path:
    """Build a gNMI Path targeting the diagnostic container."""
    path = gnmi_pb2.Path()
    iface = path.elem.add()
    iface.name = "interface"
    iface.key["name"] = interface_name
    diag = path.elem.add()
    diag.name = "sonic-diag:diagnostic"
    return path


@pytest.fixture(scope="module")
def gnmi_server():
    """Start a gNMI server on a random port and return the port."""
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    gnmi_pb2_grpc.add_gNMIServicer_to_server(GnmiServicer(), server)
    port = server.add_insecure_port("localhost:0")
    server.start()
    yield port
    server.stop(grace=2)


class TestGnmiGetDiagnostic:

    def test_healthy_interface_fixture_mode(self, gnmi_server):
        """GigabitEthernet0/0 is healthy in fixture data."""
        channel = grpc.insecure_channel(f"localhost:{gnmi_server}")
        stub = gnmi_pb2_grpc.gNMIStub(channel)

        request = gnmi_pb2.GetRequest()
        request.path.append(_make_path("GigabitEthernet0/0"))

        response = stub.Get(request, timeout=10)

        assert len(response.notification) == 1
        data = json.loads(
            response.notification[0].update[0].val.json_ietf_val
        )
        state = data["sonic-diag:diagnostic"]["state"]
        assert state["health-status"] == "HEALTHY"
        channel.close()

    def test_degraded_interface_fixture_mode(self, gnmi_server):
        """Vlan1 is admin UP / oper LOWER_LAYER_DOWN in fixture data."""
        channel = grpc.insecure_channel(f"localhost:{gnmi_server}")
        stub = gnmi_pb2_grpc.gNMIStub(channel)

        request = gnmi_pb2.GetRequest()
        request.path.append(_make_path("Vlan1"))

        response = stub.Get(request, timeout=10)

        data = json.loads(
            response.notification[0].update[0].val.json_ietf_val
        )
        state = data["sonic-diag:diagnostic"]["state"]
        assert state["health-status"] == "DEGRADED"
        assert "LINK-001" in state["diagnosis"]
        channel.close()

    def test_nonexistent_interface_returns_unknown(self, gnmi_server):
        """A non-existent interface returns UNKNOWN, not an error."""
        channel = grpc.insecure_channel(f"localhost:{gnmi_server}")
        stub = gnmi_pb2_grpc.gNMIStub(channel)

        request = gnmi_pb2.GetRequest()
        request.path.append(_make_path("NonExistent99/99/99"))

        response = stub.Get(request, timeout=10)

        data = json.loads(
            response.notification[0].update[0].val.json_ietf_val
        )
        state = data["sonic-diag:diagnostic"]["state"]
        assert state["health-status"] == "UNKNOWN"
        # The error message should mention the interface is not found
        # (exact wording varies by adapter — fixture gives ValueError, live gives gNMI error)
        assert "diagnosis" in state
        channel.close()

    def test_invalid_path_returns_grpc_error(self, gnmi_server):
        """A path that doesn't target diagnostic returns INVALID_ARGUMENT."""
        channel = grpc.insecure_channel(f"localhost:{gnmi_server}")
        stub = gnmi_pb2_grpc.gNMIStub(channel)

        path = gnmi_pb2.Path()
        path.elem.add(name="system")  # not interfaces/interface/diagnostic

        request = gnmi_pb2.GetRequest()
        request.path.append(path)

        with pytest.raises(grpc.RpcError) as exc_info:
            stub.Get(request, timeout=10)

        assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT
        channel.close()

    def test_empty_path_returns_error(self, gnmi_server):
        """No paths at all returns INVALID_ARGUMENT."""
        channel = grpc.insecure_channel(f"localhost:{gnmi_server}")
        stub = gnmi_pb2_grpc.gNMIStub(channel)

        request = gnmi_pb2.GetRequest()
        # no paths added

        with pytest.raises(grpc.RpcError) as exc_info:
            stub.Get(request, timeout=10)

        assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT
        channel.close()

    def test_multiple_interfaces_get_first_only(self, gnmi_server):
        """Only the first path is evaluated (single-path MVP)."""
        channel = grpc.insecure_channel(f"localhost:{gnmi_server}")
        stub = gnmi_pb2_grpc.gNMIStub(channel)

        request = gnmi_pb2.GetRequest()
        request.path.append(_make_path("GigabitEthernet0/0"))
        request.path.append(_make_path("Vlan1"))

        response = stub.Get(request, timeout=10)

        data = json.loads(
            response.notification[0].update[0].val.json_ietf_val
        )
        state = data["sonic-diag:diagnostic"]["state"]
        # First path wins
        assert state["health-status"] == "HEALTHY"
        channel.close()
