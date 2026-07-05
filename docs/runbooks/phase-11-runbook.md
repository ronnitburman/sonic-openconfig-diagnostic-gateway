# Phase 11 Runbook

## Prerequisites

- Phases 1–10 complete.
- `grpcio` and `grpcio-tools` installed (`pip install grpcio grpcio-tools`).

---

## 1. Generate Protobuf Stubs

Whenever `gnmi.proto` changes, regenerate:

```bash
cd app/gnmi_server/proto && bash generate.sh
```

> The script auto-fixes the flat import to a relative import. Do this once after cloning or after any proto edits.

---

## 2. Enable the gNMI Server

Add to `.env`:

```dotenv
GNMI_SERVER_ENABLED=true
GNMI_SERVER_PORT=50053
GNMI_DEFAULT_DEVICE_ID=iosxe-sandbox
```

---

## 3. Start the Service

> **Do NOT use `--reload`** — uvicorn forks the process and gRPC breaks.

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Expected output:
```
gNMI server started on port 50053
gNMI diagnostic server listening on 0.0.0.0:50053
INFO:     Started server process [12345]
INFO:     Uvicorn running on http://0.0.0.0:8080
```

Both REST (:8080) and gNMI (:50053) are running.

---

## 4. Query via Demo Script (Recommended for Demos)

```bash
# Clean JSON — no base64, no decode pipeline
python scripts/gnmi_demo.py GigabitEthernet0/0
python scripts/gnmi_demo.py Vlan1
python scripts/gnmi_demo.py --host 192.168.139.202 Ethernet0
```

Output:
```json
{
  "sonic-diag:diagnostic": {
    "state": {
      "health-status": "HEALTHY",
      "diagnosis": "No issues detected.",
      "recommended-action": "No action required.",
      "last-assessment": "2026-07-02T17:12:48+00:00",
      "source-model": "openconfig-interfaces"
    }
  }
}
```

## 5. Query via gnmic CLI

```bash
gnmic -a 127.0.0.1:50053 --insecure get \
  --path "/interfaces/interface[name=GigabitEthernet0/0]/sonic-diag:diagnostic"
```

> **Note:** gnmic 0.46 shows the value as base64-encoded bytes. Pipe through the decode helper:

```bash
# Pipe through base64 decode to see the actual JSON
gnmic -a 127.0.0.1:50053 --insecure get \
  --path "/interfaces/interface[name=GigabitEthernet0/0]/sonic-diag:diagnostic" \
  --format json 2>/dev/null \
  | python3 -c "
import sys, json, base64
data = json.load(sys.stdin)
for u in data[0]['updates']:
    for v in u['values'].values():
        print(json.dumps(json.loads(base64.b64decode(v)), indent=2))
"
```

Expected decoded output:
```json
{
  "sonic-diag:diagnostic": {
    "state": {
      "health-status": "HEALTHY",
      "diagnosis": "No issues detected.",
      "recommended-action": "No action required.",
      "last-assessment": "2026-07-02T12:34:56.789012+00:00",
      "source-model": "openconfig-interfaces"
    }
  }
}
```

---

## 6. Degraded Interface

```bash
gnmic -a 127.0.0.1:50053 --insecure get \
  --path "/interfaces/interface[name=Vlan1]/sonic-diag:diagnostic" \
  --format json 2>/dev/null | python3 -c "
import sys, json, base64
data = json.load(sys.stdin)
for u in data[0]['updates']:
    for v in u['values'].values():
        print(json.dumps(json.loads(base64.b64decode(v)), indent=2))
"
```

Expected: `health-status: "DEGRADED"` with link-state diagnostic findings.

---

## 7. Non-Existent Interface

The server returns `health-status: "UNKNOWN"` as a valid gNMI response — not a gRPC error. This allows partial results for multi-interface queries.

---

## 8. Verify with Python Client

For accurate testing, use the Python gRPC client that reads protobuf directly:

```python
import grpc, json
from app.gnmi_server.proto import gnmi_pb2, gnmi_pb2_grpc

channel = grpc.insecure_channel('127.0.0.1:50053')
stub = gnmi_pb2_grpc.gNMIStub(channel)

path = gnmi_pb2.Path()
path.elem.add(name='interfaces')
iface = path.elem.add(name='interface')
iface.key['name'] = 'GigabitEthernet0/0'
path.elem.add(name='sonic-diag:diagnostic')

req = gnmi_pb2.GetRequest(path=[path], encoding=gnmi_pb2.GetRequest.JSON_IETF)
resp = stub.Get(req, timeout=5)

for n in resp.notification:
    for u in n.update:
        print(json.loads(u.val.json_ietf_val))
```

This shows the data directly — no base64, no rendering issues.

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| `connection refused` | Server not started or port wrong | Check `lsof -i :50053` |
| `ModuleNotFoundError: app` | Proto stubs not regenerated after proto edit | `bash generate.sh` |
| `ModuleNotFoundError: gnmi_pb2` | Flat import in generated file | Regenerate (script auto-fixes) |
| gNMI server starts twice | Used `--reload` | Remove `--reload` |
| gnmic shows `null` | gnmic 0.46 display bug | Use Python client or decode pipeline |
| gnmic shows long base64 string | Expected behavior — decode with pipeline above | |

## Invalid Path (gRPC error)

```bash
gnmic -a localhost:50053 --insecure get \
  --path "/system"
```

Returns: gRPC `INVALID_ARGUMENT` — the path doesn't target the diagnostic augmentation container.

---

## Running Tests

```bash
# Unit tests (path handler + response builder)
pytest tests/unit/test_gnmi_path_handler.py tests/unit/test_gnmi_response_builder.py -v

# Integration tests (gRPC channel + live server)
pytest tests/integration/test_gnmi_server.py -v

# Full suite
pytest tests/ -v
```

Expected: 102 tests pass (20 new for Phase 11).

---

## Recompiling Protobuf Stubs

If you modify `gnmi.proto`:

```bash
cd app/gnmi_server/proto
bash generate.sh
```

---

## Disable the gNMI Server

Remove or comment out in `.env`:

```dotenv
# GNMI_SERVER_ENABLED=true
```

The REST API continues to work without it.

---

## Notes

- **The gNMI server runs on a separate port (50053)** — it does not conflict with SONiC's built-in telemetry gNMI server on 50052.
- **It's disabled by default** — added operational complexity only when needed.
- **Augmented leaves are JSON_IETF** — no protobuf-from-YANG compilation required. The YANG model (`app/yang/sonic-diagnostic.yang`) is documentation/schema.
- **Error responses are valid gNMI responses**, not gRPC errors — returned with `health-status: UNKNOWN`.
