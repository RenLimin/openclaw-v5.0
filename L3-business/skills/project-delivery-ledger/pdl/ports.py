"""PDL §2 abstract source ports (L4 must implement; L3 provides no implementation).

Method signatures follow DETAIL §2 exactly, including resolve_candidates.
"""
from __future__ import annotations

from typing import Iterable, Protocol, runtime_checkable

from .models import (
    Contract,
    CustomerEntity,
    FetchProof,
    PerformanceObligation,
    Project,
    WorkItem,
)


@runtime_checkable
class ProjectSource(Protocol):
    """Abstract project-side source port."""

    def resolve_candidates(self, customer_ref: str) -> list[CustomerEntity]:
        ...

    def enumerate_projects(self, customer: CustomerEntity) -> Iterable[Project]:
        ...

    def enumerate_work_items(self, project: Project) -> Iterable[WorkItem]:
        ...

    def enumerate_obligations(self, project: Project) -> Iterable[PerformanceObligation]:
        ...

    def snapshot_proof(self) -> FetchProof:
        ...


@runtime_checkable
class ContractSource(Protocol):
    """Abstract contract-side source port."""

    def resolve_candidates(self, customer_ref: str) -> list[CustomerEntity]:
        ...

    def enumerate_contracts(self, client: CustomerEntity) -> Iterable[Contract]:
        ...

    def snapshot_proof(self) -> FetchProof:
        ...
