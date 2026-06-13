"""
Journal d'audit append-only avec chaînage SHA-256.
ATLAS peut y écrire, jamais supprimer ni modifier une entrée passée.
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Optional


class AuditLog:
    """Journal append-only avec détection de tampering par chaînage de hachages."""

    def __init__(self, persist_path: Optional[Path] = None):
        self._entries: list[dict] = []
        self._prev_hash = "genesis"
        self._path = persist_path

    def append(self, entry: dict) -> str:
        record = {**entry, "_prev": self._prev_hash, "_ts": time.time()}
        serialized = json.dumps(record, sort_keys=True)
        entry_hash = hashlib.sha256(serialized.encode()).hexdigest()
        record["_hash"] = entry_hash
        self._prev_hash = entry_hash
        self._entries.append(record)
        if self._path:
            with open(self._path, "a") as f:
                f.write(json.dumps(record) + "\n")
        return entry_hash

    def verify_integrity(self) -> bool:
        """Retourne True si aucune entrée n'a été modifiée depuis l'écriture."""
        prev = "genesis"
        for entry in self._entries:
            stored_hash = entry.get("_hash", "")
            without_hash = {k: v for k, v in entry.items() if k != "_hash"}
            expected = hashlib.sha256(
                json.dumps(without_hash, sort_keys=True).encode()
            ).hexdigest()
            if stored_hash != expected or without_hash.get("_prev") != prev:
                return False
            prev = stored_hash
        return True

    def read(self) -> list[dict]:
        return list(self._entries)

    def __len__(self) -> int:
        return len(self._entries)
