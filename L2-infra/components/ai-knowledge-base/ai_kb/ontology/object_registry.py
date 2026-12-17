"""对象模型注册表（Object/Link Type Registry）—— fail-closed 写入门禁。

business-ontology O1（DESIGN-DETAIL-business-ontology-O1-v1.0）。

职责：
- 从 ontology_schema.yaml（唯一事实源）加载已注册类型；
- 给写路径（O2 的 ingest 对象化阶段）提供"先注册才能写"的强制校验；
- 派生 IdentityService 白名单（operational_whitelist），复用既有封闭世界判定。

本类不持有业务库连接、不写任何实例库；只做 schema 校验。YAML 是事实源，
不在数据库里另存一份（避免双写，贯彻 ADR-202612-039 D1）。
"""
from __future__ import annotations

import os
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

from .object_schema import (
    LinkType,
    ObjectType,
    OntologySchema,
    SchemaError,
    load_schema,
)

# 默认 schema 文件路径（组件根目录）
DEFAULT_SCHEMA_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "ontology_schema.yaml")
)


class RegistryError(ValueError):
    """写入违反已注册对象模型（未注册类型/越界属性/非法关系）。"""


class ObjectRegistry:
    def __init__(self, schema: OntologySchema):
        self._schema = schema

    # ---- 构造 ----
    @classmethod
    def from_file(cls, path: str = DEFAULT_SCHEMA_PATH) -> "ObjectRegistry":
        return cls(load_schema(path))

    @property
    def schema(self) -> OntologySchema:
        return self._schema

    def reload(self, path: str = DEFAULT_SCHEMA_PATH) -> "ObjectRegistry":
        self._schema = load_schema(path)
        return self

    # ---- 枚举 ----
    def list_object_types(self, *, include_corpus: bool = True) -> list:
        return [
            ot
            for ot in self._schema.object_types.values()
            if include_corpus or ot.domain != "corpus"
        ]

    def list_link_types(self) -> list:
        return list(self._schema.link_types.values())

    # ---- 对象类型校验（fail-closed）----
    def require_object_type(self, type_code: str) -> ObjectType:
        ot = self._schema.get_object_type(type_code)
        if ot is None:
            raise RegistryError(
                f"未注册的 object_type: {type_code!r}；请先在 ontology_schema.yaml 注册"
            )
        if ot.status != "active":
            raise RegistryError(f"object_type {type_code!r} 非 active（当前 {ot.status}），禁止新写入")
        return ot

    def is_registered_object_type(self, type_code: str) -> bool:
        ot = self._schema.get_object_type(type_code)
        return ot is not None and ot.status == "active"

    def validate_entity_attrs(self, type_code: str, attrs: Mapping[str, Any]) -> None:
        ot = self.require_object_type(type_code)
        unknown = [k for k in attrs if not ot.allows_property(k)]
        if unknown:
            raise RegistryError(
                f"object_type {type_code!r} 不允许属性 {unknown}；"
                f"合法属性 {list(ot.properties)}"
            )

    def validate_instance_status(self, type_code: str, status: str) -> None:
        ot = self.require_object_type(type_code)
        if not ot.allows_instance_status(status):
            raise RegistryError(
                f"object_type {type_code!r} 非法实例状态 {status!r}；合法 {list(ot.statuses)}"
            )

    def normalize_status(self, type_code: str, raw: str) -> str:
        """O4.5：权威库本地枚举 → 本体标准态。

        raw 已是标准态 → 原样；命中 status_map → 返回标准态；否则 fail-closed。
        """
        ot = self.require_object_type(type_code)
        canonical = ot.normalize_status(raw)
        if canonical is None:
            raise RegistryError(
                f"object_type {type_code!r} 无法映射权威状态 {raw!r}；"
                f"标准态 {list(ot.statuses)}，已注册映射 {list(ot.status_map)}"
            )
        return canonical

    # ---- 关系校验（fail-closed）----
    def require_link_type(self, relation_type: str) -> LinkType:
        lt = self._schema.get_link_type(relation_type)
        if lt is None:
            raise RegistryError(
                f"未注册的 link_type: {relation_type!r}；请先在 ontology_schema.yaml 注册"
            )
        if lt.status != "active":
            raise RegistryError(f"link_type {relation_type!r} 非 active（当前 {lt.status}），禁止新写入")
        return lt

    def validate_relation(
        self, subject_type: str, relation_type: str, object_type: str
    ) -> None:
        # 两端类型必须已注册
        self.require_object_type(subject_type)
        self.require_object_type(object_type)
        lt = self.require_link_type(relation_type)
        if not lt.allows_endpoints(subject_type, object_type):
            allowed = [(p.subject, p.object) for p in lt.pairs]
            raise RegistryError(
                f"link_type {relation_type!r} 不允许端点 {subject_type}->{object_type}；"
                f"合法端点对 {allowed}"
            )

    def validate_relation_metadata(
        self, relation_type: str, metadata: Optional[Mapping[str, Any]]
    ) -> None:
        """声明了 evidence_fields 的 link，溯源字段必填。"""
        lt = self.require_link_type(relation_type)
        if not lt.evidence_fields:
            return
        metadata = metadata or {}
        missing = [f for f in lt.evidence_fields if not metadata.get(f)]
        if missing:
            raise RegistryError(
                f"link_type {relation_type!r} 缺少必填溯源字段 {missing}"
            )

    # ---- 供 IdentityService 装配 ----
    def operational_whitelist(self) -> Dict[str, frozenset]:
        return self._schema.operational_whitelist()
