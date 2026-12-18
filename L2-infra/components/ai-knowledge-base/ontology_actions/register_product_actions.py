"""L2 product 域 → 运营本体装配脚本（O5，幂等）。

- 注册 domain=bangcle-contract 已存在；product 域动作挂在 product domain。
- 注册 deterministic function validate_set_product_status。
- 注册 action type set_product_status（human 级，对象类型 product）。
- 装配期开 AssemblyGate，结束关（结构/数据通道分离）。
- 幂等：已注册同名跳过，不覆盖版本。
"""
import os
import sys

_WORKSPACE = os.path.abspath(os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "..", "..",
))
_L2_ROOT = os.path.join(_WORKSPACE, "L2-infra", "components", "ai-knowledge-base")
if os.path.isdir(_L2_ROOT) and _L2_ROOT not in sys.path:
    sys.path.insert(0, _L2_ROOT)

from ai_kb.db import AIKB
from ai_kb.ontology import ActionRegistry, AssemblyGate

DOMAIN_NAME = "Product"
DOMAIN_CODE = "product"
DOMAIN_DESC = "L4 product-kb 权威产品数据的本体投影（O4.5/O5）"

_H = "ontology_actions.product_status:{}"

FUNCTIONS = [
    ("validate_set_product_status", "rule",
     _H.format("validate_set_product_status"), True),
]

ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "target_status": {
            "type": "string",
            "enum": ["active", "controlled", "reported", "retired",
                     "draft", "third_party"],
        },
    },
    "required": ["target_status"],
}

ACTIONS = [
    ("set_product_status", ACTION_SCHEMA,
     {"fn": "validate_set_product_status"}, "human", None),
]


def register_all(db_path: str) -> dict:
    db = AIKB(db_path)
    db.init_db()
    db.init_ontology_identity_tables()
    db.init_ontology_kinetic_tables()
    db.init_ontology_proposal_tables()
    db.init_ontology_saga_tables()

    domain_id = db.get_or_create_domain(DOMAIN_NAME, DOMAIN_CODE, DOMAIN_DESC)
    gate = AssemblyGate()
    gate.open()
    reg = ActionRegistry(db, gate=gate)

    summary = {"domain_id": domain_id, "functions": [], "actions": []}

    for name, kind, ref, deterministic in FUNCTIONS:
        if reg.get_function(DOMAIN_CODE, name) is None:
            reg.register_function(
                DOMAIN_CODE, name, kind, ref, deterministic=deterministic,
            )
            summary["functions"].append(f"registered:{name}")
        else:
            summary["functions"].append(f"skipped(dup):{name}")

    for name, schema, precond, approval, target in ACTIONS:
        if reg.get_action(DOMAIN_CODE, name) is None:
            reg.register_action_type(
                DOMAIN_CODE, name, "product", schema,
                precondition=precond, required_approval=approval,
                writeback_target=target,
            )
            summary["actions"].append(f"registered:{name}")
        else:
            summary["actions"].append(f"skipped(dup):{name}")

    bindings = reg.validate_action_bindings(DOMAIN_CODE)
    gate.close()
    db.commit()
    db.close()
    summary["bindings"] = bindings
    return summary


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="O5 product 域动作装配（幂等）")
    parser.add_argument("db_path")
    args = parser.parse_args()
    summary = register_all(args.db_path)
    print(f"domain_id: {summary['domain_id']}")
    for f in summary["functions"]:
        print(f"  fn {f}")
    for a in summary["actions"]:
        print(f"  act {a}")
    print(f"bindings validated: {len(summary['bindings'])}")


if __name__ == "__main__":
    main()
