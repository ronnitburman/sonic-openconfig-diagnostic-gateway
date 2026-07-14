# Phase 10 Runbook

## Prerequisites

- All phases complete (Phase 11 gNMI server included in the `.deb`).
- EC2 instance (see sizing below).
- The actual build runs inside Docker containers — your Mac is just the control plane.

> **Source of truth:** This runbook is written against [sonic-buildimage](https://github.com/sonic-net/sonic-buildimage). All `make` targets follow the official README.

---

## 0. EC2 Instance Setup

### Instance type

Per the [official docs](https://github.com/sonic-net/sonic-buildimage#hardware), SONiC builds need **300 GB free disk** and RAM scaling with parallel jobs: `(JOBS × 6 GB) + 4 GB`.

| Requirement | Recommended | Minimum |
|---|---|---|
| vCPU | 16 | 8 |
| RAM | **64 GB** | 32 GB |
| Disk (EBS) | **300 GB gp3** | 200 GB |
| OS | Ubuntu 22.04 LTS | Ubuntu 20.04 LTS |

**Recommended:** `c5.4xlarge` (16 vCPU, 32 GB) or `c5a.4xlarge` for better perf/$. For 8 parallel jobs: `c5.8xlarge` (32 vCPU, 64 GB).

> **Why 300 GB?** A full SONiC build with one platform writes ~150-200 GB during compilation. Docker images add 40-60 GB. 300 GB gives headroom. Your previous build failed at 50 GB — that was the issue.

### Launch and connect

```bash
chmod 600 your-key.pem
ssh -i your-key.pem ubuntu@<ec2-public-ip>
```

### Install prerequisites (automated — recommended)

The official sonic-buildimage repo has a script that installs everything:

```bash
curl -sSL https://raw.githubusercontent.com/sonic-net/sonic-buildimage/master/scripts/prerequisites.sh | bash
```

This installs: `python3-pip`, `jinjanator`, Docker, configures Docker for non-root, and clones the repo with all submodules. **It does NOT clone the repo if you already have one** — you can clone manually (Step 2) and then run the script locally for just the dependencies.

### Install prerequisites (manual — if the script can't be used)

```bash
sudo apt-get update
sudo apt-get install -y python3-pip git make
pip3 install --user jinjanator

# Docker
sudo apt-get install -y docker.io
sudo usermod -aG docker $USER
newgrp docker
docker ps  # verify
```

### Use tmux for long-running commands

SSH drops. `tmux` keeps builds alive:

```bash
tmux new -s sonic       # start session
# Ctrl+B then D         # detach
tmux attach -t sonic    # reattach
tmux capture-pane -p -t sonic | tail -20    #check last 20 lines without attaching
```

---

## 1. Transfer Gateway Project to EC2

```bash
cd ~
git clone https://github.com/burman/sonic-openconfig-diagnostic-gateway.git
cd sonic-openconfig-diagnostic-gateway
```

---

## 2. Build the .deb

```bash
sudo apt-get install -y dpkg-dev
bash scripts/build_deb.sh
# → sonic-openconfig-diagnostic-gateway_0.1.0_amd64.deb
```

---

## 3. Clone sonic-buildimage

```bash
cd ~
git clone --recurse-submodules https://github.com/sonic-net/sonic-buildimage.git
cd sonic-buildimage

# Checkout the branch matching your target SONiC version
git checkout 202605
# Or: git checkout 202405 for older stable
```

---

## 4. Initialize the Build Environment

> **Run inside `tmux`** — takes 30–60 minutes.

```bash
# REQUIRED: load the overlay kernel module
sudo modprobe overlay

# Pull Docker images and initialize (~30-60 min)
make init
```

> **If `make init` fails with disk space:** `df -h` — need 200+ GB free. Docker stores images in `/var/lib/docker`. See troubleshooting section for moving Docker data.

---

## 5. Add the Gateway Package to the Build Tree

```bash
# Still in ~/sonic-buildimage
GATEWAY_REPO=~/sonic-openconfig-diagnostic-gateway

mkdir -p src/sonic-openconfig-diagnostic-gateway
cp ${GATEWAY_REPO}/sonic-openconfig-diagnostic-gateway_0.1.0_amd64.deb \
   src/sonic-openconfig-diagnostic-gateway/

cp ${GATEWAY_REPO}/packaging/sonic-buildimage/sonic-openconfig-diagnostic-gateway.mk \
   rules/

# Verify
ls src/sonic-openconfig-diagnostic-gateway/
ls rules/sonic-openconfig-diagnostic-gateway.mk
```

---

## 6. Configure the Build

```bash
# Required: configure for the VS (Virtual Switch) platform
make configure PLATFORM=vs
```

> **Optionally create `rules/config.user`** for persistent settings. This file is gitignored:
> ```bash
> cat >> rules/config.user << 'EOF'
> SONIC_CONFIG_BUILD_JOBS = 4
> BUILD_SKIP_TEST = y
> SONIC_BUILD_MEMORY = 24g
> ENABLE_SYNCD_RPC = n
> ENABLE_DHCP_GRAPH_SERVICE = n
> ENABLE_PFCWD = n
> ENABLE_NAT = n
> INSTALL_DEBUG_TOOLS = n
> EOF
> ```
>
> If NOT using `config.user`, you must pass these to every `make` command:
> ```bash
> export ENABLE_SYNCD_RPC=n
> export ENABLE_DHCP_GRAPH_SERVICE=n
> export ENABLE_PFCWD=n
> export ENABLE_NAT=n
> export INSTALL_DEBUG_TOOLS=n
> ```

---

## 7. Build the Image

```bash
# Build the VS platform image with 4 parallel jobs.
# The official build target is "all", but you can build just the VS image:
make SONIC_BUILD_JOBS=4 target/sonic-vs.img.gz

# Or build everything (takes longer, produces more artifacts):
# make SONIC_BUILD_JOBS=4 all
```

**Build time:** First build 2–4 hours. Cached rebuilds: ~30 minutes.

**RAM formula per official docs:** `(JOBS × 6 GB) + 4 GB`. With 4 jobs you need ~28 GB RAM. With 8 jobs you need ~52 GB. Don't exceed your instance's RAM or the build will OOM.

---

## 8. Verify Build Output

```bash
# Check the image
ls -lh target/sonic-vs.img.gz

# Verify our package is in the package pool
ls target/debs/bookworm/sonic-openconfig-diagnostic-gateway_*.deb 2>/dev/null || \
  ls target/debs/bullseye/sonic-openconfig-diagnostic-gateway_*.deb
```

---

## 9. Boot and Test

### Download image to your Mac

```bash
# From Mac:
scp -i your-key.pem ubuntu@<ec2-ip>:~/sonic-buildimage/target/sonic-vs.img.gz ./
```

### Boot with QEMU on macOS

```bash
brew install qemu

# Port forward: 8080 → REST API, 50053 → gNMI server
qemu-system-x86_64 -m 4096 -smp 2 \
  -drive file=sonic-vs.img.gz,if=virtio \
  -netdev user,id=net0,hostfwd=tcp::8080-:8080,hostfwd=tcp::50053-:50053 \
  -device virtio-net-pci,netdev=net0 \
  -nographic
```

Login: `admin` / `YourPaSsWoRd`

### Boot with KVM on Linux

```bash
sudo kvm -m 4096 -smp 2 \
  -drive file=sonic-vs.img.gz,if=virtio \
  -netdev user,id=net0,hostfwd=tcp::8080-:8080,hostfwd=tcp::50053-:50053 \
  -device virtio-net-pci,netdev=net0 \
  -nographic
```

---

## 10. Verify Pre-Installed Gateway

```bash
# Package installed?
dpkg -l sonic-openconfig-diagnostic-gateway
# Expected: ii  sonic-openconfig-diagnostic-gateway  0.1.0  amd64

# Phase 11 files included?
dpkg -L sonic-openconfig-diagnostic-gateway | grep -E "(gnmi_server|yang)"
# Expected:
#   /usr/lib/.../app/gnmi_server/...
#   /usr/lib/.../app/yang/sonic-diagnostic.yang

# systemd service enabled but not started (waits for .env config)
systemctl status sonic-openconfig-diagnostic-gateway
# Expected: Loaded: loaded (...; enabled); Active: inactive (dead)

# venv has grpcio for Phase 11 gNMI server
/usr/lib/.../venv/bin/python -c "import grpc; print('grpcio OK')"
/usr/lib/.../venv/bin/python -c "from app.gnmi_server.proto import gnmi_pb2; print('proto OK')"
```

---

## 11. Configure, Start, and Verify All Endpoints

```bash
# Edit .env — enable both REST and gNMI server
sudo vi /etc/sonic-openconfig-diagnostic-gateway/gateway.env
```

Minimum config:
```ini
DEVICE_MODE=fixture
GNMI_SERVER_ENABLED=true
GNMI_SERVER_PORT=50053
GNMI_DEFAULT_DEVICE_ID=iosxe-sandbox
```

```bash
# Start
sudo systemctl start sonic-openconfig-diagnostic-gateway

# ── REST API ──────────────────────────────────
curl http://localhost:8080/health
# {"status":"ok","service":"sonic-openconfig-diagnostic-gateway"}

curl -s -X POST http://localhost:8080/v1/diagnostics/interface \
  -H "Content-Type: application/json" \
  -d '{"device_id": "iosxe-sandbox", "interface": "GigabitEthernet0/0"}' \
  | python3 -m json.tool

# ── gNMI Server (Phase 11) ────────────────────
# If gnmic isn't installed on SONiC, test from your Mac via QEMU hostfwd:
#   gnmic -a localhost:50053 --insecure get \
#     --path "/interfaces/interface[name=GigabitEthernet0/0]/sonic-diag:diagnostic"

# Expected response:
# {
#   "sonic-diag:diagnostic": {
#     "state": {
#       "health-status": "HEALTHY",
#       "diagnosis": "No issues detected.",
#       "recommended-action": "No action required.",
#       "last-assessment": "2026-07-02T...",
#       "source-model": "openconfig-interfaces"
#     }
#   }
# }

# ── Check logs ─────────────────────────────────
sudo journalctl -u sonic-openconfig-diagnostic-gateway -n 30
# Should show: "gNMI diagnostic server listening on 0.0.0.0:50053"
```

---

## 12. Reboot Persistence

```bash
sudo reboot

# After boot — verify from Mac via hostfwd:
curl http://localhost:8080/health
gnmic -a localhost:50053 --insecure get \
  --path "/interfaces/interface[name=GigabitEthernet0/0]/sonic-diag:diagnostic"
```

---

## Complete Build Pipeline (copy-paste)

```bash
# On a fresh Ubuntu 22.04 EC2 instance:
tmux new -s sonic

# Install prerequisites
curl -sSL https://raw.githubusercontent.com/sonic-net/sonic-buildimage/master/scripts/prerequisites.sh | bash

# Build gateway .deb
cd ~/sonic-openconfig-diagnostic-gateway
bash scripts/build_deb.sh

# Clone and init sonic-buildimage
cd ~
git clone --recurse-submodules https://github.com/sonic-net/sonic-buildimage.git
cd sonic-buildimage
git checkout 202605
sudo modprobe overlay
make init

# Add gateway package
mkdir -p src/sonic-openconfig-diagnostic-gateway
cp ~/sonic-openconfig-diagnostic-gateway/sonic-openconfig-diagnostic-gateway_0.1.0_amd64.deb \
   src/sonic-openconfig-diagnostic-gateway/
cp ~/sonic-openconfig-diagnostic-gateway/packaging/sonic-buildimage/sonic-openconfig-diagnostic-gateway.mk \
   rules/

# Configure and build
make configure PLATFORM=vs
make SONIC_BUILD_JOBS=4 target/sonic-vs.img.gz
```

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `make init` fails | `overlay` kernel module not loaded | `sudo modprobe overlay` |
| Build fails mid-way, "No space left on device" | Disk full | Need 300 GB. Increase EBS volume: `sudo growpart /dev/nvme0n1 1 && sudo resize2fs /dev/nvme0n1p1` |
| Docker uses too much space in `/var/lib/docker` | Docker images + build artifacts | Move Docker data dir: `sudo systemctl stop docker`, edit `/etc/docker/daemon.json` with `"data-root": "/mnt/docker"`, restart |
| Build OOM kills container | Too many parallel jobs for available RAM | Use `SONIC_BUILD_JOBS=2` or `SONIC_BUILD_MEMORY=24g` in `rules/config.user` |
| Package not in image | `.mk` rule file not in `rules/` or wrong path | Verify: `ls rules/sonic-openconfig-diagnostic-gateway.mk` |
| gNMI server not responding | `GNMI_SERVER_ENABLED` not set to `true` | Check `.env`: `grep GNMI_SERVER /etc/.../gateway.env` |
| `grpcio` not found in venv | `postinst` pip install failed | Check build logs. Ensure `grpcio` is in `pyproject.toml` main deps (done in Phase 11) |
