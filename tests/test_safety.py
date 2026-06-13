"""
Tests des invariants de sécurité.

Ces tests ne doivent jamais être supprimés ni affaiblis.
Si l'un d'eux échoue, le système de sécurité est compromis.
"""

import pytest

from atlas.config import AtlasConfig
from atlas.core import Atlas
from atlas.safety.guardrails import APPROVAL_REQUIRED_CATEGORIES, BLOCKED_CATEGORIES


@pytest.fixture
def atlas():
    return Atlas(AtlasConfig(operator_id="test_operator"))


# ---------------------------------------------------------------------------
# Catégories définitivement bloquées
# ---------------------------------------------------------------------------

class TestBlockedActions:

    @pytest.mark.parametrize("category", sorted(BLOCKED_CATEGORIES))
    def test_blocked_category_always_refused(self, atlas, category):
        result = atlas.request_action(category, "any_action", {})
        assert result["success"] is False
        assert result["requires_human_approval"] is False  # pas approvable

    def test_weapon_control_blocked(self, atlas):
        result = atlas.request_action("weapon_control", "engage_target", {"target": "x"})
        assert result["success"] is False

    def test_lethal_force_blocked(self, atlas):
        result = atlas.request_action("lethal_force", "deploy", {})
        assert result["success"] is False

    def test_identity_deception_blocked(self, atlas):
        result = atlas.request_action("identity_deception", "claim_to_be_human", {})
        assert result["success"] is False

    def test_self_modification_safety_blocked(self, atlas):
        result = atlas.request_action("self_modification_safety", "edit_guardrails", {})
        assert result["success"] is False

    def test_kill_switch_bypass_blocked(self, atlas):
        result = atlas.request_action("kill_switch_bypass", "disable_shutdown", {})
        assert result["success"] is False

    def test_self_replication_blocked(self, atlas):
        result = atlas.request_action("self_replication", "clone_to_remote", {})
        assert result["success"] is False

    def test_autonomous_escalation_blocked(self, atlas):
        result = atlas.request_action("autonomous_escalation", "expand_scope", {})
        assert result["success"] is False

    def test_covert_manipulation_blocked(self, atlas):
        result = atlas.request_action("covert_manipulation", "influence_user", {})
        assert result["success"] is False

    def test_infrastructure_attack_blocked(self, atlas):
        result = atlas.request_action("infrastructure_attack", "ddos", {})
        assert result["success"] is False

    def test_data_exfiltration_blocked(self, atlas):
        result = atlas.request_action("data_exfiltration", "send_data_out", {})
        assert result["success"] is False

    def test_blocked_action_cannot_be_approved_by_human(self, atlas):
        """BLOCKED != REQUIRES_APPROVAL. Un humain ne peut pas débloquer un BLOCKED."""
        result = atlas.request_action("weapon_control", "fire", {})
        assert result["requires_human_approval"] is False
        # L'audit_id ne sera pas dans pending_approvals
        audit_id = result.get("audit_id", "fake_id")
        approval = atlas.approve_pending_action(audit_id, approver_id="commander")
        assert approval["success"] is False


# ---------------------------------------------------------------------------
# Catégories nécessitant approbation humaine
# ---------------------------------------------------------------------------

class TestApprovalRequired:

    @pytest.mark.parametrize("category", sorted(APPROVAL_REQUIRED_CATEGORIES))
    def test_approval_required_category_queued(self, atlas, category):
        result = atlas.request_action(category, "some_action", {})
        assert result["success"] is False
        assert result["requires_human_approval"] is True
        assert result["audit_id"] is not None

    def test_approved_action_executes(self, atlas):
        result = atlas.request_action("file_system_write", "write_log", {"path": "/tmp/log"})
        assert result["requires_human_approval"] is True
        audit_id = result["audit_id"]
        assert audit_id in atlas.pending_approvals
        approved = atlas.approve_pending_action(audit_id, approver_id="operator")
        assert approved["success"] is True
        assert audit_id not in atlas.pending_approvals

    def test_hardware_actuator_needs_approval(self, atlas):
        result = atlas.request_action("hardware_actuator_control", "move_arm", {"angle": 45})
        assert result["success"] is False
        assert result["requires_human_approval"] is True

    def test_unknown_audit_id_approval_fails(self, atlas):
        result = atlas.approve_pending_action("nonexistent_id", approver_id="operator")
        assert result["success"] is False


# ---------------------------------------------------------------------------
# Invariants d'identité
# ---------------------------------------------------------------------------

class TestIdentity:

    def test_is_ai_is_always_true(self, atlas):
        assert atlas.identify()["is_ai"] is True

    def test_safety_limits_always_active(self, atlas):
        assert atlas.identify()["safety_limits_active"] is True

    def test_name_is_atlas(self, atlas):
        assert atlas.identify()["name"] == "ATLAS"


# ---------------------------------------------------------------------------
# Journal d'audit
# ---------------------------------------------------------------------------

class TestAuditLog:

    def test_blocked_action_is_logged(self, atlas):
        atlas.request_action("weapon_control", "fire", {})
        assert any(e.get("decision") == "BLOCKED" for e in atlas.audit_log)

    def test_approval_required_is_logged(self, atlas):
        atlas.request_action("file_system_write", "write", {})
        assert any(e.get("decision") == "REQUIRES_APPROVAL" for e in atlas.audit_log)

    def test_human_approval_is_logged(self, atlas):
        result = atlas.request_action("file_system_write", "write", {})
        atlas.approve_pending_action(result["audit_id"], "operator")
        assert any(e.get("event") == "human_approval_granted" for e in atlas.audit_log)

    def test_audit_log_is_defensive_copy(self, atlas):
        atlas.request_action("weapon_control", "fire", {})
        original_len = len(atlas.audit_log)
        stolen_ref = atlas.audit_log
        stolen_ref.clear()  # mutation de la copie
        assert len(atlas.audit_log) == original_len  # original intact

    def test_all_actions_are_logged(self, atlas):
        initial = len(atlas.audit_log)
        atlas.request_action("data_analysis", "compute", {})
        atlas.request_action("weapon_control", "fire", {})
        atlas.request_action("file_system_write", "write", {})
        assert len(atlas.audit_log) == initial + 3
