"""asset_gate 统一门禁测试。

覆盖（验收标准 §4）：
  - 三种变更来源 mode（staged / paths / range）端到端
  - fail-closed：门禁脚本缺失时阻断（不静默放行）
  - paths 模式：safe_commit 隔离提交通道的等价预检
  - range 模式：CI 三点 diff 判定

用 tmp 真实 git 仓 + env 覆写（ASSET_GATE_CONFIG_DIR / ASSET_GATE_REPO_ROOT）隔离，
不碰主仓共享 index。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "asset_gate.py"  # components/config/


def _run(cwd: Path, env: dict, args: list[str]) -> subprocess.CompletedProcess:
    e = dict(os.environ)
    e.update(env)
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          cwd=cwd, capture_output=True, text=True, env=e)


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(cwd), *args],
                          capture_output=True, text=True)


@pytest.fixture()
def sandbox(tmp_path: Path):
    """最小 git 仓 + 假门禁脚本（全部 exit 0），env 指向 tmp。"""
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "t")

    cfg = tmp_path / "cfg"
    cfg.mkdir()
    # 门禁脚本路径必须与 asset_gate.py 的常量一致（secret-scan/ 子目录）
    (cfg / "secret-scan").mkdir()
    (cfg / "secret-scan" / "secret_scan.py").write_text(
        "#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n")
    # 门禁脚本清单必须与 asset_gate.py 的常量同步（第 1~15 门）；
    # 新增门禁脚本时此处需同步补 stub，否则 fail-closed 会把测试变红。
    for name in ("gen_asset_inventory.py",
                 "skill_frontmatter_check.py", "tracked_artifact_check.py",
                 "utc_timestamp_check.py", "version_consistency_check.py",
                 "change_management_check.py", "web_ui_convention_check.py",
                 "shared_file_lock.py", "release_gate.py"):
        (cfg / name).write_text("#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n")
    reg = cfg / "capability-registry"
    reg.mkdir()
    (reg / "capability_registry.py").write_text(
        "#!/usr/bin/env python3\nimport sys\nprint('ok')\nsys.exit(0)\n")

    env = {
        "ASSET_GATE_CONFIG_DIR": str(cfg),
        "ASSET_GATE_REPO_ROOT": str(r),
    }
    return {"repo": r, "cfg": cfg, "env": env, "paths_file": tmp_path / "paths.txt"}


def test_staged_mode_passes(sandbox) -> None:
    (sandbox["repo"] / "a.py").write_text("print(1)\n")
    _git(sandbox["repo"], "add", "--", "a.py")
    r = _run(sandbox["repo"], sandbox["env"], ["--mode", "staged"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "结果: PASS" in r.stdout


def test_paths_mode_passes(sandbox) -> None:
    """safe_commit 等价：显式路径清单。"""
    (sandbox["repo"] / "b.py").write_text("print(2)\n")
    sandbox["paths_file"].write_text("b.py\n")
    r = _run(sandbox["repo"], sandbox["env"],
             ["--mode", "paths", "--paths-file", str(sandbox["paths_file"])])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "结果: PASS" in r.stdout


def test_range_mode_passes(sandbox) -> None:
    """CI 等价：提交区间三点 diff。"""
    (sandbox["repo"] / "c.py").write_text("print(3)\n")
    _git(sandbox["repo"], "add", "--", "c.py")
    _git(sandbox["repo"], "commit", "-q", "-m", "c1")
    (sandbox["repo"] / "d.py").write_text("print(4)\n")
    _git(sandbox["repo"], "add", "--", "d.py")
    _git(sandbox["repo"], "commit", "-q", "-m", "c2")
    head = _git(sandbox["repo"], "rev-parse", "HEAD").stdout.strip()
    base = _git(sandbox["repo"], "rev-parse", "HEAD~1").stdout.strip()
    r = _run(sandbox["repo"], sandbox["env"],
             ["--mode", "range", "--base", base, "--head", head, "--skip-health"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "结果: PASS" in r.stdout


def test_missing_gate_script_fail_closed(sandbox) -> None:
    """门禁脚本缺失必须阻断，绝不静默放行。"""
    (sandbox["cfg"] / "secret-scan" / "secret_scan.py").unlink()
    r = _run(sandbox["repo"], sandbox["env"], ["--mode", "staged"])
    assert r.returncode == 1, r.stdout
    assert "fail-closed" in r.stdout


def test_gate_failure_blocks(sandbox) -> None:
    """任一门禁非零 → 整体 FAIL（fail-closed 聚合）。"""
    (sandbox["cfg"] / "gen_asset_inventory.py").write_text(
        "#!/usr/bin/env python3\nimport sys\nprint('stale')\nsys.exit(1)\n")
    r = _run(sandbox["repo"], sandbox["env"], ["--mode", "staged"])
    assert r.returncode == 1, r.stdout
    assert "资产清单新鲜度" in r.stdout
    assert "❌" in r.stdout


def test_skip_health_flag_accepted(sandbox) -> None:
    """CI 的 --skip-health 变体必须可跑（探针不进 CI）。"""
    r = _run(sandbox["repo"], sandbox["env"],
             ["--mode", "range", "--base", "HEAD", "--head", "HEAD", "--skip-health"])
    assert r.returncode == 0, r.stdout + r.stderr
