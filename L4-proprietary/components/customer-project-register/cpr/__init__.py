"""CPR — Customer Project Register (L4, Bangcle proprietary).

Slice 3: offline OA contract ledger adapter.
Slice 4: offline-replayable ONES project adapter.
Slice 5: identity resolver + gate0 (whitelist, blocking, 口径 A filing).
Slice 6: S1..S5 state machine + SQLite checkpoint + aggregator wired to
         the mandatory pdl.validate_ledger S4 gate.
"""
from .aggregator import (
    AssemblyResult,
    FilingResult,
    assemble_and_validate,
    bucket_contracts_filing,
)
from .engine import (
    Engine,
    EngineContext,
    S1_INIT,
    S2_AMBIGUOUS,
    S2_IDENTITY,
    S3_COLLECT,
    S3_SOURCE_UNAVAILABLE,
    S4_FAILED,
    S4_FUZZY_PENDING,
    S4_VALIDATE,
    S5_READY,
    advance,
    assemble_from_state,
    gate1_decide,
    new_state,
    step_collect,
    step_identity,
    step_validate,
)
from .linker import (
    LinkThresholds,
    contract_year,
    end_user_equal,
    gate1_decide,
    match,
    name_similarity,
    normalize_contract_no,
    product_overlap,
    signals_for,
)
from .render import (
    Gate2Decision,
    check_report,
    gate2_sign,
    render_ledger_md,
    render_ledger_xlsx,
)
# Slice 11: cdi.use_cpr three-state flag + CPR→CDI shadow bridge (CPR-side).
from .feature_flag import (
    CutoverNotAuthorized,
    UseCPRMode,
    ensure_cutover_authorized,
    load_mode,
    parse_use_cpr,
)
from .cdi_bridge import (
    ArtifactView,
    Caliber,
    CDIContractRow,
    CDIProjectRow,
    FieldMismatch,
    ShadowCompareError,
    ShadowDiff,
    diff_views,
    ledger_to_artifact_view,
    run_shadow,
)
from .state import (
    DEFAULT_CHECKPOINT_PATH,
    CheckpointSchemaError,
    CheckpointStore,
    SCHEMA_VERSION,
)

__all__ = [
    # slice 11: cdi.use_cpr flag + CDI bridge
    "UseCPRMode", "CutoverNotAuthorized", "parse_use_cpr", "load_mode",
    "ensure_cutover_authorized",
    "Caliber", "ArtifactView", "CDIContractRow", "CDIProjectRow",
    "FieldMismatch", "ShadowDiff", "ShadowCompareError",
    "ledger_to_artifact_view", "diff_views", "run_shadow",
    "Gate2Decision", "check_report", "gate2_sign", "render_ledger_md",
    "render_ledger_xlsx",
    "AssemblyResult", "FilingResult", "assemble_and_validate",
    "bucket_contracts_filing",
    "Engine", "EngineContext",
    "S1_INIT", "S2_IDENTITY", "S2_AMBIGUOUS", "S3_COLLECT",
    "S3_SOURCE_UNAVAILABLE", "S4_VALIDATE", "S4_FUZZY_PENDING",
    "S4_FAILED", "S5_READY",
    "advance", "assemble_from_state", "gate1_decide", "new_state",
    "step_collect", "step_identity", "step_validate",
    "DEFAULT_CHECKPOINT_PATH", "CheckpointSchemaError", "CheckpointStore",
    "SCHEMA_VERSION",
    "LinkThresholds", "contract_year", "end_user_equal", "gate1_decide",
    "match", "name_similarity", "normalize_contract_no", "product_overlap",
    "signals_for",
]

__version__ = "1.0.0-slice11"


