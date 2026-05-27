"""Task and workflow models for the AI company."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    DELEGATED = "delegated"


class TaskPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


@dataclass
class Task:
    title: str
    description: str
    assigned_to: str = "unassigned"
    created_by: str = "system"
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.PENDING
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    result: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    subtasks: list[Task] = field(default_factory=list)

    def complete(self, result: str) -> None:
        self.status = TaskStatus.COMPLETED
        self.result = result
        self.updated_at = datetime.utcnow().isoformat()

    def fail(self, reason: str) -> None:
        self.status = TaskStatus.FAILED
        self.result = reason
        self.updated_at = datetime.utcnow().isoformat()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "assigned_to": self.assigned_to,
            "created_by": self.created_by,
            "priority": self.priority.value,
            "status": self.status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "result": self.result,
            "metadata": self.metadata,
        }

    def summary(self) -> str:
        return (
            f"[{self.id}] {self.title} | "
            f"Priority: {self.priority.value} | "
            f"Status: {self.status.value} | "
            f"Assigned: {self.assigned_to}"
        )
