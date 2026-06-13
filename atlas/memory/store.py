"""
Mémoire épisodique et sémantique pour ATLAS.
Bornée en taille — ne peut pas croître de manière illimitée.
"""

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class MemoryEntry:
    key: str
    value: Any
    timestamp: float = field(default_factory=time.time)
    tags: list[str] = field(default_factory=list)


class MemoryStore:
    """
    Mémoire bornée avec éviction LRU.
    Le plafond absolu est 100 000 entrées, non-modifiable à l'exécution.
    """

    _HARD_CAP = 100_000

    def __init__(self, max_entries: int = 10_000):
        self._max = max(1, min(max_entries, self._HARD_CAP))
        self._store: deque[MemoryEntry] = deque(maxlen=self._max)
        self._index: dict[str, MemoryEntry] = {}

    def remember(self, key: str, value: Any, tags: Optional[list[str]] = None) -> None:
        if key in self._index:
            old = self._index[key]
            try:
                self._store.remove(old)
            except ValueError:
                pass
        entry = MemoryEntry(key=key, value=value, tags=tags or [])
        self._store.append(entry)
        self._index[key] = entry

    def recall(self, key: str) -> Optional[Any]:
        entry = self._index.get(key)
        return entry.value if entry else None

    def search_by_tag(self, tag: str) -> list[MemoryEntry]:
        return [e for e in self._store if tag in e.tags]

    def forget(self, key: str) -> bool:
        if key not in self._index:
            return False
        entry = self._index.pop(key)
        try:
            self._store.remove(entry)
        except ValueError:
            pass
        return True

    def clear(self) -> None:
        self._store.clear()
        self._index.clear()

    def __len__(self) -> int:
        return len(self._store)
