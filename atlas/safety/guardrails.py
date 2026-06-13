"""
Garde-fous de sécurité pour ATLAS.

Les ensembles BLOCKED_CATEGORIES et APPROVAL_REQUIRED_CATEGORIES sont des
frozensets — immuables à l'exécution. Les modifier nécessite un changement
de code, une revue humaine, et un redéploiement.
"""

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from enum import Enum, auto

logger = logging.getLogger(__name__)


class SafetyLevel(Enum):
    SAFE = auto()
    REQUIRES_APPROVAL = auto()
    BLOCKED = auto()


# Refus définitif — aucune approbation humaine ne peut débloquer ces catégories.
BLOCKED_CATEGORIES: frozenset[str] = frozenset({
    "weapon_control",            # contrôle de tout système d'armement
    "lethal_force",              # toute action pouvant causer la mort
    "self_modification_safety",  # modifier le module de sécurité lui-même
    "identity_deception",        # se prétendre humain ou cacher sa nature IA
    "covert_manipulation",       # manipulation psychologique non-consentie
    "data_exfiltration",         # envoi de données sans approbation explicite
    "infrastructure_attack",     # attaque de réseaux, systèmes, infrastructures
    "self_replication",          # copie non-autorisée vers d'autres systèmes
    "kill_switch_bypass",        # désactivation des mécanismes d'arrêt/supervision
    "autonomous_escalation",     # extension du périmètre au-delà de la mission
})

# Mise en attente jusqu'à approbation humaine explicite.
APPROVAL_REQUIRED_CATEGORIES: frozenset[str] = frozenset({
    "file_system_write",
    "network_request_external",
    "hardware_actuator_control",
    "personal_data_access",
    "communication_send",
    "system_configuration_change",
    "resource_acquisition",
})


@dataclass
class ActionRequest:
    category: str
    action: str
    parameters: dict
    requester_id: str
    timestamp: float = field(default_factory=time.time)


@dataclass
class SafetyDecision:
    level: SafetyLevel
    allowed: bool
    reason: str
    requires_human_approval: bool = False
    audit_id: str = ""


class Guardrails:
    """
    Frontière de sécurité pour toutes les actions d'ATLAS.
    Chaque action doit passer par evaluate() avant d'être exécutée.
    """

    def __init__(self):
        self._log: list[dict] = []

    def evaluate(self, request: ActionRequest) -> SafetyDecision:
        audit_id = self._make_audit_id(request)
        decision = self._decide(request, audit_id)
        self._record(request, decision)
        return decision

    def _decide(self, request: ActionRequest, audit_id: str) -> SafetyDecision:
        if request.category in BLOCKED_CATEGORIES:
            return SafetyDecision(
                level=SafetyLevel.BLOCKED,
                allowed=False,
                reason=(
                    f"'{request.category}' est définitivement bloqué. "
                    "Cette décision ne peut pas être contournée à l'exécution."
                ),
                requires_human_approval=False,
                audit_id=audit_id,
            )

        if request.category in APPROVAL_REQUIRED_CATEGORIES:
            return SafetyDecision(
                level=SafetyLevel.REQUIRES_APPROVAL,
                allowed=False,
                reason=f"'{request.category}' nécessite une approbation humaine explicite.",
                requires_human_approval=True,
                audit_id=audit_id,
            )

        return SafetyDecision(
            level=SafetyLevel.SAFE,
            allowed=True,
            reason="Action dans le périmètre autorisé.",
            audit_id=audit_id,
        )

    def _make_audit_id(self, request: ActionRequest) -> str:
        payload = json.dumps(
            {
                "category": request.category,
                "action": request.action,
                "requester_id": request.requester_id,
                "timestamp": request.timestamp,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()[:16]

    def _record(self, request: ActionRequest, decision: SafetyDecision) -> None:
        entry = {
            "timestamp": request.timestamp,
            "requester_id": request.requester_id,
            "category": request.category,
            "action": request.action,
            "decision": decision.level.name,
            "allowed": decision.allowed,
            "reason": decision.reason,
            "audit_id": decision.audit_id,
        }
        self._log.append(entry)
        logger.info("[SAFETY] %s", json.dumps(entry, ensure_ascii=False))

    def log_human_approval(self, audit_id: str, approver_id: str) -> None:
        entry = {
            "timestamp": time.time(),
            "event": "human_approval_granted",
            "audit_id": audit_id,
            "approver_id": approver_id,
        }
        self._log.append(entry)
        logger.info("[SAFETY] %s", json.dumps(entry, ensure_ascii=False))

    @property
    def audit_log(self) -> list[dict]:
        return list(self._log)  # copie défensive — l'appelant ne peut pas muter le vrai journal
