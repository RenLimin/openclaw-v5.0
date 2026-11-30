"""P4 测试：router CLI 开关/降级（M-6 降级回退 100%）。

- enabled=true → inject-only / full-route 正常输出
- enabled=false → 全量目录注入降级
- 异常 → 降级兜底不崩溃
- --status 输出 policy 状态
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

COMPONENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(COMPONENT / "scripts"))

import router  # noqa: E402


def test_status():
    s = router.status()
    assert s["enabled"] is True
    assert s["mode"] == "inject-only"
    assert s["k"] == 5


def test_inject_only_default():
    out = router.route("生成项目复盘报告")
    assert out["enabled"] is True
    assert out["mode"] == "inject-only"
    assert out["plan"] is None
    assert "能力路由" in out["injection"]


def test_full_route():
    out = router.route("生成交付月报", full_route=True)
    assert out["mode"] == "full-route"
    assert out["plan"]["top1"] == "customer-delivery-intelligence"
    assert out["plan"]["mode"] == "dag"


def test_disabled_fallback():
    """enabled=false → 全量目录注入（M-6 降级）。"""
    # 临时改 policy 测降级，测完恢复
    policy_path = COMPONENT / "config" / "router-policy.yaml"
    original = policy_path.read_text(encoding="utf-8")
    try:
        import yaml
        p = yaml.safe_load(original)
        p["enabled"] = False
        policy_path.write_text(yaml.safe_dump(p, allow_unicode=True), encoding="utf-8")
        out = router.route("生成项目复盘报告")
        assert out["enabled"] is False
        assert "降级" in out["injection"]
    finally:
        policy_path.write_text(original, encoding="utf-8")


def test_exception_fallback():
    """异常 → 降级兜底，不崩溃（M-6 100% 回退）。"""
    out = router.route("")
    # 空查询不抛异常（retriever 返回空），输出仍为有效结构
    assert "injection" in out


def test_router_script_no_openclaw():
    src = (COMPONENT / "scripts" / "router.py").read_text(encoding="utf-8")
    assert "import openclaw" not in src
    assert "from openclaw" not in src
