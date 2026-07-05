"""Parse gNMI paths to extract interface diagnostic requests."""

from __future__ import annotations

from app.gnmi_server.proto import gnmi_pb2


class GnmiPathError(ValueError):
    """Raised when a gNMI path is not a valid diagnostic augmentation path."""


class GnmiPathHandler:
    """Parses gNMI Path messages and extracts interface diagnostic params."""

    DIAGNOSTIC_CONTAINER = "diagnostic"

    # Valid namespace prefixes for our augmentation
    VALID_CONTAINER_NAMES = {
        "diagnostic",
        "sonic-diag:diagnostic",
    }

    def extract_request(self, path: gnmi_pb2.Path) -> dict:
        """Parse a gNMI Path into a request dict.

        Args:
            path: A gNMI Path proto message.

        Returns:
            {
                "feature": "interface-diagnostic",
                "interface_name": "GigabitEthernet0/0",
            }

        Raises:
            GnmiPathError: if the path doesn't target the diagnostic
                augmentation container.
        """
        # Normalize — handle both Path.elem (structured) and Path.element (list of strings)
        elems: list[dict] = self._normalize_elements(path)

        if not elems:
            raise GnmiPathError("Empty path — cannot determine target")

        # Expected path structure:
        #   elem[0] = "interfaces"
        #   elem[1] = "interface" with key "name" = "<iface-name>"
        #   elem[2] = "diagnostic" or "sonic-diag:diagnostic"

        # Skip the first element if it's "interfaces" — many clients prepend this
        root = elems[0].get("name", "")
        if root == "interfaces":
            elems = elems[1:]

        if len(elems) < 2:
            raise GnmiPathError(
                f"Path too short: need at least 'interface[name=X]/diagnostic', "
                f"got {[e.get('name', '?') for e in elems]}"
            )

        # Extract interface name from the interface element
        iface_elem = elems[0]
        if iface_elem.get("name") != "interface":
            raise GnmiPathError(
                f"Expected 'interface', got '{iface_elem.get('name')}'"
            )

        interface_name = (iface_elem.get("key") or {}).get("name")
        if not interface_name:
            raise GnmiPathError(
                "No 'name' key in interface path element. "
                "Expected: interface[name=GigabitEthernet0/0]"
            )

        # Verify the last element targets our diagnostic container
        container = elems[1].get("name", "")
        if container not in self.VALID_CONTAINER_NAMES:
            raise GnmiPathError(
                f"Expected 'sonic-diag:diagnostic' or 'diagnostic', "
                f"got '{container}'"
            )

        return {
            "feature": "interface-diagnostic",
            "interface_name": interface_name,
        }

    # ── Internal ───────────────────────────────────────────────────

    @staticmethod
    def _normalize_elements(path: gnmi_pb2.Path) -> list[dict]:
        """Extract path elements from both Path.elem and Path.element."""
        elems: list[dict] = []

        # Preferred: structured PathElem
        for elem in path.elem:
            d: dict = {"name": elem.name}
            if elem.key:
                d["key"] = dict(elem.key)
            elems.append(d)

        # Fallback: string-based element (gnmic sometimes uses this)
        if not elems and path.element:
            for element in path.element:
                # element is a string like "interfaces/interface[name=Ethernet0]/diagnostic"
                # Parse it into structured form
                parts = element.split("/")
                for part in parts:
                    if not part:
                        continue
                    if "[" in part and "=" in part:
                        name, rest = part.split("[", 1)
                        key_str = rest.rstrip("]")
                        k, v = key_str.split("=", 1)
                        elems.append({"name": name, "key": {k: v}})
                    else:
                        elems.append({"name": part})

        return elems
