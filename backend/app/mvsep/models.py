from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass
class MVSEPAlgorithm:
    order_id: int
    name: str


@dataclass
class MVSEPJobStatus:
    status: str
    raw: dict
