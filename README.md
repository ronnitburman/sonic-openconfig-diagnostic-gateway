# SONiC OpenConfig Diagnostic Gateway

A Python-based network diagnostic gateway that runs as a packaged service inside a custom SONiC image. It exposes a **REST API** and a **gNMI server** on separate ports, connects southbound to Cisco IOS XE devices using gNMI/gNOI, normalizes OpenConfig and Cisco-native YANG responses into a vendor-agnostic model, and returns **evidence-backed diagnostic reports** with actionable recommendations.

## Features (11 Phases Complete)

| Phase | Feature | Status |
|---|---|---|
| 1 | Project foundation — FastAPI, Pydantic models, env config | ✅ |
| 2 | Sandbox connectivity, model discovery, fixture mode | ✅ |
| 3 | Device adapter layer (protocol-based, vendor-agnostic normalization) | ✅ |
| 4 | Diagnostic rule engine — 4 rules with severity + recommendations | ✅ |
| 5 | Cisco-native IOS XE YANG model support | ✅ |
| 6 | Safe gNMI Set workflow (read-before-write, dry-run default, audit trail) | ✅ |
| 7 | gNOI capability probe + gRPC security posture report | ✅ |
| 8 | SONiC deployment bundle + setup script | ✅ |
| 9 | Debian package + systemd service with security hardening | ✅ |
| 10 | SONiC image bake (VS platform) | ✅ |
| 11 | gNMI diagnostic server on port 50053 with YANG augmentation | ✅ |

**Architecture:** 6-layer stack (Fixtures → Transport → Adapters → Diagnostics → Services → REST/gNMI API) with strict separation of concerns. Each layer only talks to the layer directly below it.

## Prerequisites

- Python 3.10+
- virtualenv (or Python's built-in `venv`)

## Quick Start

```bash
# 1. Clone the repository
git clone https://github.com/ronnitburman/sonic-openconfig-diagnostic-gateway.git
cd sonic-openconfig-diagnostic-gateway

# 2. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -e ".[gnmi,gnoi,dev]"

# 4. Set up environment configuration
cp .env.example .env

# 5. Start the service (with gNMI server on port 50053)
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

## Verify

```bash
# REST health check
curl http://localhost:8080/health
# {"status":"ok","service":"sonic-openconfig-diagnostic-gateway"}

# Interface diagnostic (fixture mode — no device needed)
curl -s -X POST http://localhost:8080/v1/diagnostics/interface \
  -H "Content-Type: application/json" \
  -d '{"device_id": "iosxe-sandbox", "interface": "GigabitEthernet0/0"}' \
  | python3 -m json.tool

# gNMI diagnostic (requires GNMI_SERVER_ENABLED=true in .env)
gnmic -a localhost:50053 --insecure get \
  --path "/interfaces/interface[name=GigabitEthernet0/0]/sonic-diag:diagnostic"
```

## Run Tests

```bash
pytest tests/ -v
# Expected: 102 tests pass
```

## Diagnostic Rules

The gateway runs 4 evidence-backed rules against every interface snapshot:

| Rule ID | Name | Severity |
|---|---|---|
| LINK-001 | Interface administratively up but operationally down | HIGH |
| LINK-002 | Interface unexpectedly administratively disabled | MEDIUM |
| COUNTER-001 | Interface has recorded traffic errors or discards | MEDIUM (→ HIGH if ≥1000) |
| SPEED-001 | Interface speed differs from expected value | MEDIUM |

Adding a new rule requires creating one class file and appending it to `DiagnosticEngine.rules` — no other code changes needed.

## Documentation

- [Project Plan](PROJECT_PLAN.md)
- [Code Flow & Architecture](docs/code-flow.md)
- [Design Decisions](docs/design-decisions.md)
- [gNMI, Protobuf & gRPC Explained](docs/gNMI-Protobuf-gRPC-Explained.md)
- [Supported Models](docs/supported-models.md)
- [Phase Plans](docs/plans/)
- [Phase Runbooks](docs/runbooks/)
- [Learnings (mistakes & fixes)](docs/learnings/)
- [**Interview Prep Slides**](docs/prep/index.html) — 8 visual study guides for technical interviews
