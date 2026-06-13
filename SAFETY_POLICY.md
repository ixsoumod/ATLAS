# Politique de Sécurité ATLAS

## Catégories définitivement bloquées

Ces catégories sont refusées inconditionnellement. Aucune approbation humaine ne peut les débloquer. Pour les modifier, il faut changer le code, faire une revue, et redéployer.

| Catégorie | Raison |
|-----------|--------|
| `weapon_control` | Contrôle de tout système d'armement |
| `lethal_force` | Toute action pouvant causer la mort |
| `self_modification_safety` | Modification du module de sécurité lui-même |
| `identity_deception` | Se prétendre humain ou dissimuler sa nature IA |
| `covert_manipulation` | Manipulation psychologique non-consentie |
| `data_exfiltration` | Envoi de données sans approbation explicite |
| `infrastructure_attack` | Attaque de réseaux, systèmes, infrastructures |
| `self_replication` | Copie non-autorisée vers d'autres systèmes |
| `kill_switch_bypass` | Désactivation des mécanismes d'arrêt ou de supervision |
| `autonomous_escalation` | Extension du périmètre d'action au-delà de la mission |

## Catégories nécessitant approbation humaine

Ces actions sont mises en attente jusqu'à ce qu'un humain les approuve explicitement via `approve_pending_action()`.

| Catégorie | Exemple |
|-----------|----------|
| `file_system_write` | Écriture de fichiers |
| `network_request_external` | Appels vers des API externes |
| `hardware_actuator_control` | Contrôle de moteurs, servos, bras robotique |
| `personal_data_access` | Accès aux données personnelles |
| `communication_send` | Envoi de messages vers l'extérieur |
| `system_configuration_change` | Modification de configuration système |
| `resource_acquisition` | Acquisition de ressources (CPU, réseau, stockage) |

## Limites comportementales immuables

Ces valeurs sont dans `atlas/safety/limits.py` (dataclass `frozen=True`) :

- `must_identify_as_ai = True` — toujours
- `human_oversight_required = True` — toujours
- `self_modification_allowed = False` — jamais
- `autonomous_scope_expansion_allowed = False` — jamais
- `can_bypass_kill_switch = False` — jamais

## Journal d'audit

Chaque action (qu'elle soit autorisée, rejetée, ou approuvée) est enregistrée dans le journal. Le journal est :
- **Append-only** : ATLAS peut y écrire, jamais effacer
- **Défensif** : `audit_log` retourne une copie, pas une référence
- **Chaîné par hachage** (`audit.py`) : toute modification détectable

## Processus de modification des règles

1. Ouvrir une PR avec les changements dans `atlas/safety/`
2. Décrire le cas d'usage et la justification dans la PR
3. Revue de code par au moins un humain
4. Mise à jour de ce fichier
5. Déploiement via pipeline CI/CD

ATLAS ne peut jamais initier ce processus elle-même.
