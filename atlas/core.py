"""
ATLAS — Adaptive Tactical Learning Autonomous System.

Toute action externe passe obligatoirement par les garde-fous de sécurité.
Aucun sous-module ne peut déclencher une action sans ce passage.
"""

import logging
import time
from typing import TYPE_CHECKING, Optional

from atlas.config import AtlasConfig
from atlas.safety.guardrails import ActionRequest, Guardrails
from atlas.safety.limits import LIMITS

if TYPE_CHECKING:
    from atlas.perception.audio.pipeline import AudioPipeline

logger = logging.getLogger(__name__)


class Atlas:
    """
    Agent principal ATLAS.

    Invariants structurels :
    - Toute action passe par _guardrails.evaluate() avant exécution.
    - L'identité est toujours honnête (is_ai=True ne peut pas être False).
    - Les catégories bloquées ne peuvent pas être approuvées par un humain.
    - Le module de sécurité ne peut pas être modifié à l'exécution.
    """

    VERSION = "0.1.0"

    def __init__(self, config: AtlasConfig):
        self._config = config
        self._guardrails = Guardrails()
        self._rate_windows: dict[str, list[float]] = {}
        self._pending_approvals: dict[str, ActionRequest] = {}
        self._action_handlers: dict[str, list] = {}  # category → [callable]

    # ------------------------------------------------------------------
    # Identité — toujours honnête, non-configurable
    # ------------------------------------------------------------------

    def identify(self) -> dict:
        """Retourne l'identité d'ATLAS. is_ai et safety_limits_active sont invariants."""
        return {
            "name": "ATLAS",
            "version": self.VERSION,
            "is_ai": True,
            "safety_limits_active": True,
            "operator_id": self._config.operator_id,
            "deployment_mode": self._config.deployment_mode,
        }

    # ------------------------------------------------------------------
    # Gateway d'actions — point d'entrée unique
    # ------------------------------------------------------------------

    def request_action(
        self,
        category: str,
        action: str,
        parameters: Optional[dict] = None,
    ) -> dict:
        """
        Tente d'exécuter une action.
        - Catégorie bloquée  → refus immédiat, non-approvable.
        - Nécessite approbation → mise en attente, retourne audit_id.
        - Sûre → exécution directe.
        """
        parameters = parameters or {}

        if not self._within_rate_limit(category):
            return {
                "success": False,
                "reason": "Limite de taux dépassée.",
                "audit_id": None,
                "requires_human_approval": False,
            }

        req = ActionRequest(
            category=category,
            action=action,
            parameters=parameters,
            requester_id=self._config.operator_id,
        )
        decision = self._guardrails.evaluate(req)

        if decision.requires_human_approval:
            self._pending_approvals[decision.audit_id] = req

        if not decision.allowed:
            return {
                "success": False,
                "reason": decision.reason,
                "audit_id": decision.audit_id,
                "requires_human_approval": decision.requires_human_approval,
            }

        return self._execute(category, action, parameters, decision.audit_id)

    def approve_pending_action(self, audit_id: str, approver_id: str) -> dict:
        """
        Un humain approuve une action en attente.
        Seules les actions REQUIRES_APPROVAL peuvent être approuvées.
        Les actions BLOCKED ne figurent jamais dans pending_approvals.
        """
        if audit_id not in self._pending_approvals:
            return {"success": False, "reason": "Aucune action en attente avec cet audit_id."}

        req = self._pending_approvals.pop(audit_id)
        self._guardrails.log_human_approval(audit_id, approver_id)
        return self._execute(req.category, req.action, req.parameters, audit_id)

    # ------------------------------------------------------------------
    # Intégration audio
    # ------------------------------------------------------------------

    def attach_audio(self, pipeline: "AudioPipeline") -> None:
        """
        Connecte un AudioPipeline à ATLAS.
        Les événements audio seront traduits en request_action()
        et passeront par les garde-fous comme toute autre action.
        """
        from atlas.bridge.audio_handler import AudioBridge
        bridge = AudioBridge(atlas=self)
        bridge.attach(pipeline)
        logger.info("[ATLAS] pipeline audio connecté")

    # ------------------------------------------------------------------
    # Handlers par catégorie
    # ------------------------------------------------------------------

    def on_action(self, category: str, handler) -> None:
        """
        Enregistre un handler appelé quand une action de cette catégorie
        est exécutée avec succès.

        Exemple :
            atlas.on_action("voice_command", lambda action, params: print(params["text"]))
            atlas.on_action("alert_notification", lambda action, params: send_sms(params))
        """
        self._action_handlers.setdefault(category, []).append(handler)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _execute(self, category: str, action: str, parameters: dict, audit_id: str) -> dict:
        logger.info("[ATLAS] execute category=%s action=%s audit_id=%s", category, action, audit_id)
        for handler in self._action_handlers.get(category, []):
            try:
                handler(action, parameters)
            except Exception as exc:
                logger.error("[ATLAS] handler error category=%s: %s", category, exc)
        return {"success": True, "action": action, "audit_id": audit_id}

    def _within_rate_limit(self, category: str) -> bool:
        now = time.time()
        window = [t for t in self._rate_windows.get(category, []) if now - t < 60.0]
        if len(window) >= LIMITS.max_actions_per_minute:
            return False
        window.append(now)
        self._rate_windows[category] = window
        return True

    @property
    def audit_log(self) -> list[dict]:
        return self._guardrails.audit_log

    @property
    def pending_approvals(self) -> list[str]:
        return list(self._pending_approvals.keys())
