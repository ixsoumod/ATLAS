from dataclasses import dataclass
from typing import Optional


@dataclass
class AtlasConfig:
    operator_id: str
    deployment_mode: str = "assistant"  # "assistant" | "research" | "robotics"
    log_level: str = "INFO"
    audit_log_path: Optional[str] = None
    max_memory_entries: int = 10_000
