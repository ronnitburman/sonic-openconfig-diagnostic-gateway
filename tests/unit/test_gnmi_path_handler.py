"""Unit tests for gNMI path handler."""

import pytest

from app.gnmi_server.proto import gnmi_pb2
from app.gnmi_server.path_handler import GnmiPathHandler, GnmiPathError


def _make_path(*elem_defs: tuple) -> gnmi_pb2.Path:
    """Helper: build a gNMI Path from tuples of (name, optional_key_dict)."""
    path = gnmi_pb2.Path()
    for name, *rest in elem_defs:
        elem = path.elem.add()
        elem.name = name
        if rest:
            for k, v in rest[0].items():
                elem.key[k] = v
    return path


class TestExtractRequest:
    """Happy path and edge cases for extract_request."""

    def test_extracts_interface_name_with_prefix(self):
        handler = GnmiPathHandler()
        path = _make_path(
            ("interfaces",),
            ("interface", {"name": "GigabitEthernet0/0"}),
            ("sonic-diag:diagnostic",),
        )
        result = handler.extract_request(path)
        assert result == {
            "feature": "interface-diagnostic",
            "interface_name": "GigabitEthernet0/0",
        }

    def test_extracts_without_interfaces_prefix(self):
        handler = GnmiPathHandler()
        path = _make_path(
            ("interface", {"name": "Eth1/0"}),
            ("diagnostic",),
        )
        result = handler.extract_request(path)
        assert result["interface_name"] == "Eth1/0"
        assert result["feature"] == "interface-diagnostic"

    def test_extracts_with_vlan_interface(self):
        handler = GnmiPathHandler()
        path = _make_path(
            ("interfaces",),
            ("interface", {"name": "Vlan1"}),
            ("diagnostic",),
        )
        result = handler.extract_request(path)
        assert result["interface_name"] == "Vlan1"

    def test_extracts_with_hyphenated_name(self):
        handler = GnmiPathHandler()
        path = _make_path(
            ("interface", {"name": "GigabitEthernet1/0/1"}),
            ("sonic-diag:diagnostic",),
        )
        result = handler.extract_request(path)
        assert result["interface_name"] == "GigabitEthernet1/0/1"


class TestErrorPaths:
    """Invalid paths that should raise GnmiPathError."""

    def test_empty_path(self):
        handler = GnmiPathHandler()
        path = gnmi_pb2.Path()
        with pytest.raises(GnmiPathError, match="Empty path"):
            handler.extract_request(path)

    def test_too_short_path(self):
        handler = GnmiPathHandler()
        path = _make_path(("interfaces",))
        with pytest.raises(GnmiPathError, match="too short"):
            handler.extract_request(path)

    def test_wrong_root_element(self):
        handler = GnmiPathHandler()
        path = _make_path(
            ("system",),
            ("interface", {"name": "Eth0"}),
            ("diagnostic",),
        )
        with pytest.raises(GnmiPathError, match="interface"):
            handler.extract_request(path)

    def test_missing_interface_name_key(self):
        handler = GnmiPathHandler()
        path = _make_path(
            ("interface",),  # no name key
            ("diagnostic",),
        )
        with pytest.raises(GnmiPathError, match="No 'name' key"):
            handler.extract_request(path)

    def test_wrong_container_name(self):
        handler = GnmiPathHandler()
        path = _make_path(
            ("interface", {"name": "Eth0"}),
            ("state",),  # not diagnostic
        )
        with pytest.raises(GnmiPathError, match="diagnostic"):
            handler.extract_request(path)

    def test_only_interface_no_container(self):
        handler = GnmiPathHandler()
        path = _make_path(
            ("interface", {"name": "Eth0"}),
        )
        with pytest.raises(GnmiPathError, match="too short"):
            handler.extract_request(path)
