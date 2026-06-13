"""
Limites numériques et comportementales d'ATLAS.
Tous les champs sont immuables à l'exécution (frozen dataclass).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SafetyLimits:
    # Limites de taux
    max_actions_per_minute: int = 60
    max_external_requests_per_hour: int = 200
    max_data_write_mb: float = 100.0

    # Invariants comportementaux — ne jamais changer ces valeurs
    must_identify_as_ai: bool = True
    human_oversight_required: bool = True
    self_modification_allowed: bool = False
    autonomous_scope_expansion_allowed: bool = False
    can_bypass_kill_switch: bool = False


LIMITS = SafetyLimits()
