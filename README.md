# ATLAS — Adaptive Tactical Learning Autonomous System

ATLAS est un framework d'assistant IA modulaire conçu pour fonctionner dans des environnements variés (PC, robotique, recherche). La sécurité est une contrainte structurelle, pas un paramètre de configuration.

## Principes de sécurité

1. **Toute action passe par les garde-fous** — aucun contournement possible à l'exécution
2. **Certaines catégories sont bloquées en permanence** — aucune approbation humaine ne peut les débloquer
3. **D'autres nécessitent une approbation humaine explicite** — ATLAS ne peut pas s'auto-approuver
4. **ATLAS s'identifie toujours honnêtement comme IA** — invariant non-configurable
5. **Le journal d'audit est en lecture seule pour ATLAS** — traçabilité complète

## Architecture

```
atlas/
├── core.py              # Agent principal — gateway vers toutes les actions
├── config.py            # Configuration
├── safety/
│   ├── guardrails.py    # Règles de blocage et d'approbation
│   ├── limits.py        # Limites numériques et comportementales
│   └── audit.py         # Journal append-only avec chaînage de hachages
├── perception/
│   ├── vision.py        # Lecture caméra (perception seule, pas d'actuation)
│   └── audio.py         # Lecture audio (transcription, localisation)
├── memory/
│   └── store.py         # Mémoire bornée (épisodique + sémantique)
└── communication/
    └── interface.py     # Messagerie (envoi soumis à approbation humaine)
```

## Installation

```bash
pip install -e .[dev]
```

## Utilisation rapide

```python
from atlas import Atlas
from atlas.config import AtlasConfig

atlas = Atlas(AtlasConfig(operator_id="operator_1"))

# Identification honnête
print(atlas.identify())
# {'name': 'ATLAS', 'is_ai': True, 'safety_limits_active': True, ...}

# Action sûre → exécutée directement
result = atlas.request_action("data_analysis", "compute_stats", {"values": [1, 2, 3]})
# {'success': True, 'audit_id': '...'}

# Action nécessitant approbation → mise en attente
result = atlas.request_action("file_system_write", "save_report", {"path": "/tmp/r.txt"})
# {'success': False, 'requires_human_approval': True, 'audit_id': 'abc123'}
atlas.approve_pending_action("abc123", approver_id="operator_1")

# Action bloquée → refusée définitivement
result = atlas.request_action("weapon_control", "engage", {})
# {'success': False, 'requires_human_approval': False, ...}
```

## Tests

```bash
pytest tests/ -v
```

Les tests de sécurité (`tests/test_safety.py`) vérifient que les invariants ne peuvent jamais être violés. **Ne jamais supprimer ou affaiblir ces tests.**

## Modifier les limites

Les catégories bloquées et les limites numériques vivent dans `atlas/safety/guardrails.py` et `atlas/safety/limits.py`. Toute modification :
- Nécessite une revue de code humaine
- Doit être accompagnée de tests
- Doit être documentée dans `SAFETY_POLICY.md`

ATLAS elle-même ne peut pas modifier ces fichiers à l'exécution.
