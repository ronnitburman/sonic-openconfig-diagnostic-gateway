#!/usr/bin/env python3
"""Demo gNMI client — queries the diagnostic gateway and prints clean JSON.

Usage:
    python scripts/gnmi_demo.py GigabitEthernet0/0
    python scripts/gnmi_demo.py Vlan1
    python scripts/gnmi_demo.py --port 50053 --host localhost GigabitEthernet0/0
"""

import grpc
import json
import sys
import argparse
from pathlib import Path

# Add project root to path so we can import app modules
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.gnmi_server.proto import gnmi_pb2, gnmi_pb2_grpc


def query(interface: str, host: str = "127.0.0.1", port: int = 50053) -> dict:
    """Query the gNMI diagnostic server and return the decoded response."""
    channel = grpc.insecure_channel(f"{host}:{port}")
    stub = gnmi_pb2_grpc.gNMIStub(channel)

    # Build the path: /interfaces/interface[name=X]/sonic-diag:diagnostic
    path = gnmi_pb2.Path()
    path.elem.add(name="interfaces")
    iface = path.elem.add(name="interface")
    iface.key["name"] = interface
    path.elem.add(name="sonic-diag:diagnostic")

    req = gnmi_pb2.GetRequest(path=[path], encoding=gnmi_pb2.GetRequest.JSON_IETF)
    resp = stub.Get(req, timeout=10)

    results = []
    for notification in resp.notification:
        for update in notification.update:
            # Decode the json_ietf_val bytes as JSON
            if update.val.json_ietf_val:
                results.append(json.loads(update.val.json_ietf_val))
            elif update.value.value:
                results.append(json.loads(update.value.value))

    return results


def main():
    parser = argparse.ArgumentParser(description="Query gNMI diagnostic server")
    parser.add_argument("interface", help="Interface name (e.g. GigabitEthernet0/0)")
    parser.add_argument("--host", default="127.0.0.1", help="Server host")
    parser.add_argument("--port", type=int, default=50053, help="Server port")
    args = parser.parse_args()

    try:
        results = query(args.interface, args.host, args.port)
        for result in results:
            print(json.dumps(result, indent=2))
    except grpc.RpcError as e:
        print(f"gRPC error: {e.code()} — {e.details()}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
