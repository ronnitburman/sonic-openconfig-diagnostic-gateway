"""gNMI server — serves augmented diagnostic leaves via gRPC."""

from __future__ import annotations

import grpc
from concurrent import futures

from app.config import settings
from app.models import DeviceTarget
from app.adapters import create_adapter
from app.diagnostics.report_builder import ReportBuilder

from app.gnmi_server.proto import gnmi_pb2, gnmi_pb2_grpc
from app.gnmi_server.path_handler import GnmiPathHandler, GnmiPathError
from app.gnmi_server.response_builder import DiagnosticResponseBuilder


class GnmiServicer(gnmi_pb2_grpc.gNMIServicer):
    """Implements the gNMI Get RPC for diagnostic augmentation.

    When a client requests:
        /interfaces/interface[name=X]/sonic-diag:diagnostic

    This server:
        1. Fetches the interface snapshot via the device adapter
        2. Runs the diagnostic engine
        3. Returns the augmented leaves as JSON_IETF
    """

    def __init__(self) -> None:
        self._path_handler = GnmiPathHandler()
        self._response_builder = DiagnosticResponseBuilder()
        self._report_builder = ReportBuilder()

    def Get(self, request, context) -> gnmi_pb2.GetResponse:
        """Handle a gNMI Get request.

        Supports a single path per request.  The path must target the
        sonic-diag:diagnostic augmentation container.
        """
        # Extract the first path from the request
        paths = request.path
        if not paths:
            context.set_code(grpc.StatusCode.INVALID_ARGUMENT)
            context.set_details("At least one path is required")
            return gnmi_pb2.GetResponse()

        path = paths[0]

        # Parse the path
        try:
            parsed = self._path_handler.extract_request(path)
        except GnmiPathError as exc:
            context.set_code(grpc.StatusCode.INVALID_ARGUMENT)
            context.set_details(str(exc))
            return gnmi_pb2.GetResponse()

        interface_name = parsed["interface_name"]

        # Build the southbound device target from config
        device = DeviceTarget(
            device_id=settings.gnmi_default_device_id,
            host=settings.gnmi_host or "",
            port=settings.gnmi_port,
            username=settings.gnmi_username,
            password=settings.gnmi_password,
            insecure=settings.gnmi_insecure,
        )

        # Fetch + diagnose + respond
        try:
            adapter = create_adapter(device)
            snapshot = adapter.get_interface_snapshot(interface_name)
            report = self._report_builder.build(
                snapshot=snapshot,
                device_id=device.device_id,
            )
            return self._response_builder.build_get_response(path, report)

        except Exception as exc:
            return self._response_builder.build_error_response(
                path, str(exc)
            )


def start_gnmi_server(port: int | None = None) -> grpc.Server:
    """Start the gNMI server (blocking — run in a thread).

    Args:
        port: Override the port from settings. Defaults to
              settings.gnmi_server_port (50053).

    Returns:
        The gRPC server instance (already started).
    """
    listen_port = port or settings.gnmi_server_port
    listen_addr = f"0.0.0.0:{listen_port}"

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        options=[
            ("grpc.max_receive_message_length", 10 * 1024 * 1024),
        ],
    )
    gnmi_pb2_grpc.add_gNMIServicer_to_server(GnmiServicer(), server)
    server.add_insecure_port(listen_addr)
    server.start()

    print(f"gNMI diagnostic server listening on {listen_addr}")

    # Block forever so the daemon thread keeps the server alive
    server.wait_for_termination()
