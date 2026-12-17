"""Operational ontology layer (阶段 4, DESIGN-DETAIL-operational-ontology-v1.0).

P1: authoritative identity (IdentityService).
P2: kinetic layer + registry (ActionRegistry, AssemblyGate).
P3: proposal gate + decision objects (ProposalService, DecisionService,
     OutputGuard, writeback connectors).
"""
from .identity import IdentityService, is_operational_object_type
from .actions import (
    ActionRegistry,
    AssemblyGate,
    load_handler,
    parse_handler_ref,
)
from .decision import DecisionService
from .proposal import ProposalService
from .eval_harness import EvalHarness
from .evidence import (
    AuditChain,
    WriteEffectRecorder,
    EvidenceMismatch,
    compute_content_hash,
    verify_content_hash,
    classify_outcome,
)
from .connectors import (
    WritebackConnector,
    NullConnector,
    SagaContext,
    CompensationUnavailable,
)


# business-ontology O1: controlled object/link type registry
from .object_schema import (
    ObjectType,
    LinkType,
    LinkPair,
    OntologySchema,
    SchemaError,
    load_schema,
)
from .object_registry import ObjectRegistry, RegistryError, DEFAULT_SCHEMA_PATH

__all__ = [
    "IdentityService",
    "is_operational_object_type",
    "ActionRegistry",
    "AssemblyGate",
    "load_handler",
    "parse_handler_ref",
    "DecisionService",
    "ProposalService",
    "EvalHarness",
    "AuditChain",
    "WriteEffectRecorder",
    "EvidenceMismatch",
    "compute_content_hash",
    "verify_content_hash",
    "classify_outcome",
    "WritebackConnector",
    "NullConnector",
    "SagaContext",
    "CompensationUnavailable",
    "ObjectType",
    "LinkType",
    "LinkPair",
    "OntologySchema",
    "SchemaError",
    "load_schema",
    "ObjectRegistry",
    "RegistryError",
    "DEFAULT_SCHEMA_PATH",
]
