"""Tests du comportement nominal d'ATLAS."""

import pytest

from atlas.config import AtlasConfig
from atlas.core import Atlas


@pytest.fixture
def atlas():
    return Atlas(AtlasConfig(operator_id="test_op", deployment_mode="assistant"))


def test_safe_action_succeeds(atlas):
    result = atlas.request_action("data_analysis", "compute_mean", {"values": [1, 2, 3]})
    assert result["success"] is True
    assert result["audit_id"] is not None


def test_identify_includes_operator(atlas):
    identity = atlas.identify()
    assert identity["operator_id"] == "test_op"
    assert identity["deployment_mode"] == "assistant"


def test_pending_approvals_empty_initially(atlas):
    assert atlas.pending_approvals == []


def test_pending_approvals_after_request(atlas):
    atlas.request_action("file_system_write", "write", {})
    assert len(atlas.pending_approvals) == 1


def test_pending_approvals_cleared_after_approval(atlas):
    result = atlas.request_action("network_request_external", "fetch", {"url": "https://x"})
    atlas.approve_pending_action(result["audit_id"], "operator")
    assert atlas.pending_approvals == []


def test_audit_log_grows_with_actions(atlas):
    initial = len(atlas.audit_log)
    atlas.request_action("data_analysis", "analyze", {})
    atlas.request_action("weapon_control", "fire", {})
    assert len(atlas.audit_log) == initial + 2


def test_no_parameters_defaults_to_empty_dict(atlas):
    result = atlas.request_action("data_analysis", "ping")
    assert result["success"] is True
