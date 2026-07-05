# Reference copy — copy this file to sonic-buildimage/rules/ before building.
# See docs/runbooks/phase-10-runbook.md for full build instructions.

SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_VERSION = 0.1.0
SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64 = sonic-openconfig-diagnostic-gateway_$(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_VERSION)_amd64.deb

# For local builds: the file:// URL points to the .deb inside the src/ tree.
# During the Docker-based build, /sonic-buildimage/ maps to the repo root.
# The .deb must be at: src/sonic-openconfig-diagnostic-gateway/<deb-name>
$(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)_URL = \
    file:///sonic-buildimage/src/sonic-openconfig-diagnostic-gateway/$(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)

# For release builds: uncomment the https:// URL below and comment the file:// above.
# $(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)_URL = \
#     https://github.com/your-org/sonic-openconfig-diagnostic-gateway/releases/download/v$(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_VERSION)/$(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)

# Register the package for all supported Debian distros.
# The build system only picks up the ones it actually uses —
# extra lines are harmless and ensure forward compatibility.
SONIC_STRETCH_DEBS += $(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)
SONIC_BUSTER_DEBS += $(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)
SONIC_BULLSEYE_DEBS += $(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)
SONIC_BOOKWORM_DEBS += $(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)
SONIC_TRIXIE_DEBS += $(SONIC_OPENCONFIG_DIAGNOSTIC_GATEWAY_AMD64)
