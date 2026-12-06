"""OaWriteEndpoint — 泛微 OA 真实写端点插口（P4.2 契约，DESIGN v1.0 §3.3）。

为什么存在：系统从未对 OA 做过"写"，真实写端点 URL/字段/nonce 不能臆造。
本模块把"真实写"隔离成一个插口：

- 默认 FrozenWriteEndpoint 恒 fail-closed（submit RuntimeError / readback None）。
- 真实实现 CapturedHttpWriteEndpoint 留待 P4.2：端点契约来自 owner 人工
  抓包（只读取证），且必须满足"单据白名单 + owner 当次明确指令"双校验，
  由装配层显式注入；本文件不硬编码任何生产 URL、不含密钥。

红线（USER.md「OA/P4 真写回执行红线」）：没有 owner 当次、针对具体单据+
动作的明确指令，任何路径都不得触达真实 OA。
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Protocol, runtime_checkable


@runtime_checkable
class OaWriteEndpoint(Protocol):
    """真实 OA 写端点的最小契约。"""

    def submit(self, target: Dict[str, Any]) -> str:
        """提交一次真实写，返回接收方回执（receipt）。失败必须抛异常。"""
        ...

    def readback(self, target: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """写后独立读回：{"matched": bool, "receipt": str|None,
        "payload": str|None}；无法独立核验返回 None。"""
        ...


class FrozenWriteEndpoint:
    """默认实现：真实写未授权，恒 fail-closed。

    P4.2（owner 抓包契约 + 单据白名单 + 当次授权）闭合前，OaWritebackConnector
    持有的就是这个实现；dry_run=False 调 submit 必抛错，readback 恒 None
    （→ 效果证据落 indeterminate，绝不自证成功）。
    """

    def submit(self, target: Dict[str, Any]) -> str:
        raise RuntimeError(
            "OA 真实写端点冻结：P4.2 未闭合（需 owner 人工抓包契约 + "
            "测试单据白名单 + owner 当次明确指令）。已拒绝真实写。"
        )

    def readback(self, target: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return None


__all__ = ["OaWriteEndpoint", "FrozenWriteEndpoint"]
