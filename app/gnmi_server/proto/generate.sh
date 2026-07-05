#!/usr/bin/env bash
# generate.sh — Compile gnmi.proto into Python stubs.
#
# Run from the proto directory:
#   cd app/gnmi_server/proto && bash generate.sh

set -euo pipefail

cd "$(dirname "$0")"

# Find the grpc_tools proto include path
PROTO_INCLUDE=$(python3 -c 'import grpc_tools, os; print(os.path.dirname(grpc_tools.__file__))')/_proto

echo "Compiling gnmi.proto..."
echo "  Include: ${PROTO_INCLUDE}"

python3 -m grpc_tools.protoc \
    -I . \
    -I "${PROTO_INCLUDE}" \
    --python_out=. \
    --grpc_python_out=. \
    gnmi.proto

# Fix generated import — protoc produces flat imports, but we need
# relative imports since the proto files live in a Python subpackage.
sed -i '' 's/^import gnmi_pb2 as gnmi__pb2$/from . import gnmi_pb2 as gnmi__pb2/' gnmi_pb2_grpc.py

echo "Generated:"
ls -l gnmi_pb2.py gnmi_pb2_grpc.py
