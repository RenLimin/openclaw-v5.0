"""business-ontology O1：对象模型注册层测试（纯逻辑，零 DB/网络）。"""
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_kb.ontology import (
    DEFAULT_SCHEMA_PATH,
    ObjectRegistry,
    RegistryError,
    SchemaError,
)
from ai_kb.ontology.object_schema import parse_schema


VALID_RAW = {
    "version": 1,
    "object_types": [
        {
            "code": "product", "domain": "product",
            "authoritative_layer": "L4",
            "authoritative_source": "product-kb:product",
            "identity_keys": ["code"],
            "properties": ["sku", "status"],
            "statuses": ["active", "retired"],
        },
        {
            "code": "contract", "domain": "contract",
            "authoritative_layer": "L4",
            "authoritative_source": "bdms:cr_contracts",
            "identity_keys": ["code"],
            "properties": ["amount"],
            "statuses": ["active"],
        },
    ],
    "link_types": [
        {"code": "references", "pairs": [{"subject": "contract", "object": "product"}]},
    ],
}


# ---------- schema 加载/自洽 ----------

def test_baseline_yaml_loads_and_self_consistent():
    reg = ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)
    assert reg.is_registered_object_type("product")
    assert reg.is_registered_object_type("contract")
    assert reg.is_registered_object_type("sku")
    # 语料对象已注册
    assert reg.is_registered_object_type("doc_asset")
    # 多态 belongs_to 各端点对
    for s, o in [("sku", "product"), ("product", "product_line"),
                 ("product_category", "product_line"), ("doc_asset", "product")]:
        reg.validate_relation(s, "belongs_to", o)


def test_duplicate_object_code_rejected():
    raw = {"version": 1, "object_types": [
        dict(VALID_RAW["object_types"][0]),
        dict(VALID_RAW["object_types"][0]),
    ]}
    with pytest.raises(SchemaError, match="重复"):
        parse_schema(raw)


def test_missing_required_field_rejected():
    raw = {"version": 1, "object_types": [{"code": "x", "domain": "d"}]}
    with pytest.raises(SchemaError, match="authoritative_layer"):
        parse_schema(raw)


def test_bad_layer_rejected():
    ot = dict(VALID_RAW["object_types"][0]); ot["authoritative_layer"] = "L9"
    raw = {"version": 1, "object_types": [ot]}
    with pytest.raises(SchemaError, match="authoritative_layer"):
        parse_schema(raw)


def test_link_dangling_endpoint_rejected():
    raw = {"version": 1, "object_types": [dict(VALID_RAW["object_types"][0])],
           "link_types": [{"code": "r", "pairs": [{"subject": "product", "object": "ghost"}]}]}
    with pytest.raises(SchemaError, match="object 未注册"):
        parse_schema(raw)


def test_duplicate_link_pair_rejected():
    p = {"subject": "contract", "object": "product"}
    raw = {"version": 1, "object_types": VALID_RAW["object_types"],
           "link_types": [{"code": "references", "pairs": [dict(p), dict(p)]}]}
    with pytest.raises(SchemaError, match="端点对重复"):
        parse_schema(raw)


def test_duplicate_link_code_rejected():
    raw = {"version": 1, "object_types": VALID_RAW["object_types"],
           "link_types": [
               {"code": "references", "pairs": [{"subject": "contract", "object": "product"}]},
               {"code": "references", "pairs": [{"subject": "contract", "object": "product"}]},
           ]}
    with pytest.raises(SchemaError, match="link_type code 重复"):
        parse_schema(raw)


def test_version_must_be_int():
    with pytest.raises(SchemaError, match="version"):
        parse_schema({"version": "1", "object_types": []})


# ---------- registry fail-closed ----------

@pytest.fixture()
def reg():
    return ObjectRegistry(parse_schema(VALID_RAW))


def test_unregistered_object_type_raises(reg):
    with pytest.raises(RegistryError, match="未注册的 object_type"):
        reg.require_object_type("customer")


def test_unregistered_object_type_predicate_false(reg):
    assert reg.is_registered_object_type("customer") is False
    assert reg.is_registered_object_type("product") is True


def test_entity_attr_out_of_bounds_raises(reg):
    with pytest.raises(RegistryError, match="不允许属性"):
        reg.validate_entity_attrs("product", {"sku": "A1", "price": 9})  # price 未注册


def test_entity_attr_ok(reg):
    reg.validate_entity_attrs("product", {"sku": "A1", "status": "active"})


def test_instance_status_illegal_raises(reg):
    with pytest.raises(RegistryError, match="非法实例状态"):
        reg.validate_instance_status("contract", "expired")  # contract 只声明 active


def test_unregistered_link_raises(reg):
    with pytest.raises(RegistryError, match="未注册的 link_type"):
        reg.validate_relation("contract", "governs", "product")


def test_relation_endpoint_mismatch_raises(reg):
    # references 只允许 contract->product，反向 product->contract 非法
    with pytest.raises(RegistryError, match="不允许端点"):
        reg.validate_relation("product", "references", "contract")


def test_relation_ok(reg):
    reg.validate_relation("contract", "references", "product")


def test_evidence_fields_required():
    raw = {
        "version": 1,
        "object_types": VALID_RAW["object_types"],
        "link_types": [{
            "code": "references",
            "evidence_fields": ["evidence_doc_id", "chunk_span"],
            "pairs": [{"subject": "contract", "object": "product"}],
        }],
    }
    r = ObjectRegistry.parse if False else ObjectRegistry(parse_schema(raw))
    with pytest.raises(RegistryError, match="缺少必填溯源字段"):
        r.validate_relation_metadata("references", {"evidence_doc_id": "d1"})
    r.validate_relation_metadata("references",
                                 {"evidence_doc_id": "d1", "chunk_span": "12:20"})


def test_operational_whitelist_excludes_corpus():
    reg = ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)
    wl = reg.operational_whitelist()
    assert "product" in wl and "contract" in wl
    all_types = set().union(*wl.values())
    assert "doc_asset" not in all_types  # 语料对象不享受 CWA 身份保证
    assert "product" in wl["product"] and "sku" in wl["product"]


def test_retired_object_type_blocks_writes():
    ot = dict(VALID_RAW["object_types"][0]); ot["status"] = "retired"
    r = ObjectRegistry(parse_schema({"version": 1, "object_types": [ot]}))
    assert r.is_registered_object_type("product") is False
    with pytest.raises(RegistryError, match="非 active"):
        r.require_object_type("product")
