"""CPR slice 5 — entity identity disambiguation + gate0 decision."""
from .blockers import block_key, build_blocks
from .resolver import (EntityRegistry, EntityRegistryError, FilingClass,
                       Gate0Decision, approve_gate0, build_basis,
                       classify_contract_filing, is_archived_contract,
                       load_entity_registry, resolve_customer)

__all__ = ["block_key", "build_blocks", "EntityRegistry", "EntityRegistryError",
           "FilingClass", "Gate0Decision", "approve_gate0", "build_basis",
           "classify_contract_filing", "is_archived_contract",
           "load_entity_registry", "resolve_customer"]
