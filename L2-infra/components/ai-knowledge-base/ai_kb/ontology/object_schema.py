"""受控对象模型（Object/Link Type）—— 纯数据模型与 YAML 加载/校验。

business-ontology O1（DESIGN-DETAIL-business-ontology-O1-v1.0）。

设计约束：
- YAML（ontology_schema.yaml）是唯一事实源；本模块只负责加载与自洽校验，零副作用。
- object_type / link_type 必须先注册，写路径方可使用（fail-closed），强制点见 registry.py。
- 权威在 L4，L2 只存指针与 link；authoritative_source 声明真值库表，避免第二份业务库。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

import yaml


class SchemaError(ValueError):
    """对象模型 schema 非法（结构/互引/枚举不自洽）。"""


VALID_LAYERS = {"L1", "L2", "L3", "L4"}
VALID_STATUSES_OT = {"active", "retired", "draft"}
VALID_CARDINALITY = {"one-to-one", "one-to-many", "many-to-one", "many-to-many", "mixed"}


@dataclass(frozen=True)
class LinkPair:
    subject: str
    object: str


@dataclass(frozen=True)
class ObjectType:
    code: str
    domain: str
    description: str
    authoritative_layer: str
    authoritative_source: str
    identity_keys: Tuple[str, ...]
    properties: Tuple[str, ...] = ()
    statuses: Tuple[str, ...] = ("active",)
    status: str = "active"  # 注册生命周期：active/retired/draft
    # O4.5：权威库本地枚举 → 本体标准态映射（可空；空=该类型无本地枚举适配）
    status_map: Mapping[str, str] = field(default_factory=dict)

    def allows_property(self, key: str) -> bool:
        return key in self.properties

    def allows_instance_status(self, status: str) -> bool:
        return status in self.statuses

    def normalize_status(self, raw: str) -> Optional[str]:
        """权威库本地状态 → 本体标准态；无法映射返回 None（调用方 fail-closed）。"""
        if raw in self.statuses:
            return raw
        return self.status_map.get(raw)


@dataclass(frozen=True)
class LinkType:
    code: str
    description: str
    pairs: Tuple[LinkPair, ...]
    cardinality: str = "mixed"
    evidence_fields: Tuple[str, ...] = ()
    status: str = "active"

    def allows_endpoints(self, subject_type: str, object_type: str) -> bool:
        return any(p.subject == subject_type and p.object == object_type for p in self.pairs)


@dataclass(frozen=True)
class OntologySchema:
    version: int
    object_types: Dict[str, ObjectType] = field(default_factory=dict)
    link_types: Dict[str, LinkType] = field(default_factory=dict)

    # ---- 查询 ----
    def get_object_type(self, code: str) -> Optional[ObjectType]:
        return self.object_types.get(code)

    def get_link_type(self, code: str) -> Optional[LinkType]:
        return self.link_types.get(code)

    def operational_whitelist(self) -> Dict[str, frozenset]:
        """派生 IdentityService 需要的 domain -> object_type 白名单。

        语料域（corpus）不享受封闭世界身份保证，故排除；只暴露业务权威对象。
        """
        out: Dict[str, set] = {}
        for ot in self.object_types.values():
            if ot.domain == "corpus":
                continue
            out.setdefault(ot.domain, set()).add(ot.code)
        return {d: frozenset(s) for d, s in out.items()}


# ---------------- 加载与校验 ----------------

_REQUIRED_OT = ("code", "domain", "authoritative_layer", "authoritative_source", "identity_keys")
_REQUIRED_LT = ("code", "pairs")


def load_schema(path: str) -> OntologySchema:
    """从 YAML 加载并完整校验；任何不自洽抛 SchemaError。"""
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, dict):
        raise SchemaError("schema 根节点必须是映射")
    return parse_schema(raw)


def parse_schema(raw: Dict[str, Any]) -> OntologySchema:
    version = raw.get("version")
    if not isinstance(version, int):
        raise SchemaError("version 必须是整数")

    object_types = _parse_object_types(raw.get("object_types") or [])
    link_types = _parse_link_types(raw.get("link_types") or [], object_types)

    return OntologySchema(version=version, object_types=object_types, link_types=link_types)


def _as_str_list(value: Any, field_name: str) -> Tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and v for v in value):
        raise SchemaError(f"{field_name} 必须是非空字符串列表")
    return tuple(value)


def _parse_object_types(items: Any) -> Dict[str, ObjectType]:
    if not isinstance(items, list):
        raise SchemaError("object_types 必须是列表")
    result: Dict[str, ObjectType] = {}
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise SchemaError(f"object_types[{idx}] 必须是映射")
        ctx = f"object_types[{idx}]"
        for key in _REQUIRED_OT:
            if not item.get(key):
                raise SchemaError(f"{ctx} 缺少必填字段 {key}")
        code = item["code"]
        if code in result:
            raise SchemaError(f"object_type code 重复: {code}")
        layer = item["authoritative_layer"]
        if layer not in VALID_LAYERS:
            raise SchemaError(f"{ctx}({code}) authoritative_layer 非法: {layer}")
        status = item.get("status", "active")
        if status not in VALID_STATUSES_OT:
            raise SchemaError(f"{ctx}({code}) status 非法: {status}")
        identity_keys = _as_str_list(item["identity_keys"], f"{ctx}({code}).identity_keys")
        properties = tuple(item.get("properties") or [])
        statuses = tuple(item.get("statuses") or ["active"])
        if not all(isinstance(v, str) and v for v in properties):
            raise SchemaError(f"{ctx}({code}) properties 必须是字符串列表")
        if not all(isinstance(v, str) and v for v in statuses):
            raise SchemaError(f"{ctx}({code}) statuses 必须是字符串列表")
        raw_map = item.get("status_map") or {}
        if not isinstance(raw_map, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in raw_map.items()
        ):
            raise SchemaError(f"{ctx}({code}) status_map 必须是 字符串→字符串 映射")
        bad_targets = [v for v in raw_map.values() if v not in statuses]
        if bad_targets:
            raise SchemaError(
                f"{ctx}({code}) status_map 目标态 {bad_targets} 不在 statuses {list(statuses)}"
            )
        result[code] = ObjectType(
            code=code,
            domain=item["domain"],
            description=item.get("description", ""),
            authoritative_layer=layer,
            authoritative_source=item["authoritative_source"],
            identity_keys=identity_keys,
            properties=properties,
            statuses=statuses,
            status=status,
            status_map=dict(raw_map),
        )
    return result


def _parse_link_types(items: Any, object_types: Dict[str, ObjectType]) -> Dict[str, LinkType]:
    if not isinstance(items, list):
        raise SchemaError("link_types 必须是列表")
    result: Dict[str, LinkType] = {}
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise SchemaError(f"link_types[{idx}] 必须是映射")
        ctx = f"link_types[{idx}]"
        for key in _REQUIRED_LT:
            if item.get(key) in (None, "", []):
                raise SchemaError(f"{ctx} 缺少必填字段 {key}")
        code = item["code"]
        if code in result:
            raise SchemaError(f"link_type code 重复: {code}")
        cardinality = item.get("cardinality", "mixed")
        if cardinality not in VALID_CARDINALITY:
            raise SchemaError(f"{ctx}({code}) cardinality 非法: {cardinality}")
        raw_pairs = item["pairs"]
        if not isinstance(raw_pairs, list) or not raw_pairs:
            raise SchemaError(f"{ctx}({code}) pairs 必须是非空列表")
        pairs: List[LinkPair] = []
        seen: set = set()
        for j, p in enumerate(raw_pairs):
            if not isinstance(p, dict) or not p.get("subject") or not p.get("object"):
                raise SchemaError(f"{ctx}({code}).pairs[{j}] 需含 subject/object")
            s, o = p["subject"], p["object"]
            if s not in object_types:
                raise SchemaError(f"{ctx}({code}).pairs[{j}] subject 未注册: {s}")
            if o not in object_types:
                raise SchemaError(f"{ctx}({code}).pairs[{j}] object 未注册: {o}")
            if (s, o) in seen:
                raise SchemaError(f"{ctx}({code}).pairs[{j}] 端点对重复: {s}->{o}")
            seen.add((s, o))
            pairs.append(LinkPair(subject=s, object=o))
        evidence = tuple(item.get("evidence_fields") or [])
        if not all(isinstance(v, str) and v for v in evidence):
            raise SchemaError(f"{ctx}({code}) evidence_fields 必须是字符串列表")
        result[code] = LinkType(
            code=code,
            description=item.get("description", ""),
            pairs=tuple(pairs),
            cardinality=cardinality,
            evidence_fields=evidence,
            status=item.get("status", "active"),
        )
    return result
