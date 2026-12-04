"""safe_commit 健壮性 hotfix 回归测试（2026-12-04）。

覆盖两个真实事故缺陷：
- 缺陷 A：sh() 用 text=True 未指定 errors，git push 中文/混合字节输出含非 UTF-8
  字节（0xef）时 UnicodeDecodeError 崩溃，提交成功却报失败、push 未送达。
- 缺陷 B：资产清单"鸡生蛋"——新增文件在隔离 index 提交时，提交内清单仍是基线
  计数，pre-push freshness 首次必 FAIL。refresh_inventory_in_index 须在临时 index
  内重算并注入同一提交，且幂等。

全部在临时 git 仓库隔离验证，不碰主仓共享 index。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

CONFIG_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CONFIG_DIR))
import safe_commit as sc  # noqa: E402

INV_REL = "docs/architecture/01-asset-inventory.md"

# 桩生成器：模拟真实 gen_asset_inventory.py --stdout —— 读 git ls-files（尊重
# GIT_INDEX_FILE）并把索引文件清单输出，故新增文件 add 后输出必然变化。
FAKE_GEN = (
    "import subprocess\n"
    "out = subprocess.run(['git','ls-files'], capture_output=True, text=True).stdout\n"
    "print('# inventory\\n')\n"
    "print(out)"
)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "r"
    r.mkdir()
    g = ["git", "-C", str(r)]
    subprocess.run(["git", "init", "-q", str(r)], check=True)
    subprocess.run(g + ["config", "user.email", "t@example.com"], check=True)
    subprocess.run(g + ["config", "user.name", "t"], check=True)
    # 受管清单（旧内容）+ 一个已存在组件文件
    inv = r / INV_REL
    inv.parent.mkdir(parents=True, exist_ok=True)
    inv.write_text("# inventory\n\ncode.py\n", encoding="utf-8")
    (r / "code.py").write_text("print('old')\n", encoding="utf-8")
    subprocess.run(g + ["add", "--", "."], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "init"], check=True)
    # 桩生成器
    (r / "fake_gen.py").write_text(FAKE_GEN, encoding="utf-8")
    return r


def _temp_index(repo: Path) -> tuple[str, dict]:
    fd, idx = tempfile.mkstemp(prefix="tidx.")
    os.close(fd)
    env = {"GIT_INDEX_FILE": idx}
    r = sc.sh(["git", "read-tree", "HEAD"], cwd=repo, env=env)
    assert r.returncode == 0, r.stderr
    return idx, env


def test_sh_tolerates_non_utf8_output() -> None:
    """AC1：子进程输出非 UTF-8 字节时 sh() 不抛 UnicodeDecodeError。"""
    r = sc.sh([sys.executable, "-c",
               "import sys; sys.stdout.buffer.write(b'\\xff\\xfe\\xef ok')"])
    assert isinstance(r.stdout, str)          # 已被解码为 str（坏字节被替换）
    assert "ok" in r.stdout


def test_inventory_refreshed_inside_temp_index(repo: Path) -> None:
    """AC2：新增文件 add 后，清单在同一临时 index 内被重算注入并回写工作树。"""
    # 新增一个组件文件并加进临时 index（模拟 safe_commit 的 add 阶段）
    (repo / "new_module.py").write_text("print('new')\n", encoding="utf-8")
    idx, env = _temp_index(repo)
    try:
        add = sc.sh(["git", "add", "--", "new_module.py"], cwd=repo, env=env)
        assert add.returncode == 0, add.stderr

        injected = sc.refresh_inventory_in_index(
            repo, env,
            inventory_gen=repo / "fake_gen.py",
            inventory_rel=INV_REL,
        )
        assert injected == INV_REL

        # 临时 index 内的清单必须反映新文件
        show = sc.sh(["git", "show", f":{INV_REL}"], cwd=repo, env=env)
        assert show.returncode == 0
        assert "new_module.py" in show.stdout
        assert "code.py" in show.stdout

        # 工作树清单也已回写（保持提交后 git status 干净）
        wt = (repo / INV_REL).read_text(encoding="utf-8")
        assert "new_module.py" in wt

        # 新文件确实只在临时 index，未污染共享 index
        shared = subprocess.run(["git", "-C", str(repo), "ls-files", "--cached"],
                                capture_output=True, text=True).stdout
        assert "new_module.py" not in shared
    finally:
        os.unlink(idx)


def test_inventory_refresh_is_idempotent(repo: Path) -> None:
    """AC3：清单已一致时再跑返回 False，不产生差异。"""
    (repo / "new_module.py").write_text("x\n", encoding="utf-8")
    idx, env = _temp_index(repo)
    try:
        sc.sh(["git", "add", "--", "new_module.py"], cwd=repo, env=env)
        first = sc.refresh_inventory_in_index(
            repo, env, inventory_gen=repo / "fake_gen.py", inventory_rel=INV_REL)
        assert first == INV_REL
        second = sc.refresh_inventory_in_index(
            repo, env, inventory_gen=repo / "fake_gen.py", inventory_rel=INV_REL)
        assert second is None
    finally:
        os.unlink(idx)


def test_refresh_skipped_without_generator(repo: Path) -> None:
    """无生成器（如普通临时库）时安全跳过，返回 False。"""
    idx, env = _temp_index(repo)
    try:
        assert sc.refresh_inventory_in_index(
            repo, env, inventory_gen=repo / "nope_gen.py",
            inventory_rel=INV_REL) is None
    finally:
        os.unlink(idx)
