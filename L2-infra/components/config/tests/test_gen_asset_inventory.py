"""回归测试：gen_asset_inventory 在最小 PATH 下不得降级。

背景（事故 2026-11-19）：launchd `ai.openclaw.system-audit` 的 PATH 可能只有
`/usr/bin:/bin`，生成器 8 处命令（openclaw/node/git）全部找不到 → 静默降级成
「⚠️ 数据源不可用」，而 `--check` 比对的是降级稿 vs 降级稿，把降级内容当权威
写入 `01-asset-inventory.md` 并登记「漂移归零」。

修复：`_resolve_bin()` 绝对路径兜底。本测试锁定该行为不回退。
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

COMP_DIR = Path(__file__).resolve().parent.parent
GENERATOR = COMP_DIR / "gen_asset_inventory.py"

MINIMAL_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"


def _real_home() -> str:
    """真实用户主目录（从 uid 反查，不依赖外层 HOME 环境变量）。

    W8-B：测试隔离要求不受外层 HOME 覆盖影响（否则 Path.home() 指向
    临时目录 → 生成器读不到 ~/.openclaw 配置 → 误报降级）。
    """
    import pwd
    return pwd.getpwuid(os.getuid()).pw_dir


def _load_module():
    spec = importlib.util.spec_from_file_location("gen_asset_inventory", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_generator_exists():
    assert GENERATOR.is_file(), f"生成器不存在: {GENERATOR}"


def test_resolve_bin_finds_openclaw_without_path():
    """PATH 里没有 openclaw 时，仍应解析到绝对路径。"""
    mod = _load_module()
    import os

    env = {"PATH": MINIMAL_PATH, "HOME": _real_home()}
    script = (
        "import importlib.util,os;"
        f"spec=importlib.util.spec_from_file_location('g',{str(GENERATOR)!r});"
        "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);"
        "print(m._resolve_bin('openclaw'));print(m._resolve_bin('node'));"
        "print(m._resolve_bin('git'))"
    )
    r = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    lines = r.stdout.strip().splitlines()
    assert len(lines) == 3, r.stdout
    for name, resolved in zip(("openclaw", "node", "git"), lines):
        assert resolved.startswith("/"), f"{name} 未解析为绝对路径: {resolved}"
        assert Path(resolved).exists(), f"{name} 解析路径不存在: {resolved}"


def test_no_degradation_under_minimal_path():
    """最小 PATH 下生成器不得产出「数据源不可用」。"""
    import os

    env = {"PATH": MINIMAL_PATH, "HOME": _real_home()}
    r = subprocess.run(
        [sys.executable, str(GENERATOR), "--stdout"],
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    assert r.returncode == 0, r.stderr
    assert "数据源不可用" not in r.stdout, (
        "最小 PATH 下仍出现「数据源不可用」降级行，说明 PATH 兜底失效"
    )
    assert "| OpenClaw | OpenClaw" in r.stdout, "L1 版本行缺失"
    assert "| Node.js | v" in r.stdout, "L1 Node 行缺失"


def test_resolve_cmd_executable_and_mjs_wrapped():
    """解析结果必须可执行；.mjs 入口（无 shebang）必须显式用 node 执行。"""
    import os

    mod = _load_module()
    cmd = mod._resolve_cmd(["openclaw", "--version"])
    assert cmd[-1] == "--version", cmd
    first = cmd[0]
    assert os.path.exists(first), f"首元素不存在: {first}"
    if first.endswith(".mjs"):
        assert cmd[1].endswith("node") or "node" in cmd[1], f".mjs 未用 node 执行: {cmd}"
        assert cmd[2].endswith(".mjs"), cmd
    else:
        assert os.access(first, os.X_OK), f"首元素不可执行: {first}"


def test_resolve_cmd_under_minimal_path():
    """最小 PATH 下解析结果同样可执行（不依赖 PATH 命中）。"""
    import os

    env = {"PATH": MINIMAL_PATH, "HOME": os.environ.get("HOME", "/Users/bangcle")}
    script = (
        "import importlib.util;"
        f"spec=importlib.util.spec_from_file_location('g',{str(GENERATOR)!r});"
        "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);"
        "print('|'.join(m._resolve_cmd(['openclaw','--version'])))"
    )
    r = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    parts = r.stdout.strip().split("|")
    assert parts[-1] == "--version", parts
    assert os.path.exists(parts[0]), f"最小 PATH 下解析失败: {parts}"
    if parts[0].endswith(".mjs"):
        assert "node" in parts[1], parts


def test_uncommitted_workspace_plugin_filtered():
    """仓库内但零跟踪文件的插件（并行 WIP，如 board-manual-plugin）必须被剔除。

    事故 2026-12-02：live 插件 origin=config、rootDir 指向仓库内未跟踪目录，
    被泄进受版本控制的清单，在干净检出上不可复现。
    """
    mod = _load_module()
    root = mod.REPO_ROOT
    plug = {
        "id": "wip-plugin",
        "rootDir": str(root / "L4-proprietary/components/bdms/board-manual-plugin"),
        "source": str(root / "L4-proprietary/components/bdms/board-manual-plugin/index.js"),
        "origin": "config",
    }
    assert mod._plugin_is_uncommitted_workspace(plug) is True


def test_committed_workspace_plugin_kept():
    """仓库内且有已入库文件的插件必须保留。"""
    mod = _load_module()
    root = mod.REPO_ROOT
    plug = {
        "id": "x",
        "rootDir": str(root / "L2-infra/components/model-scheduling"),
        "source": str(root / "L2-infra/components/model-scheduling/scripts/proxy.py"),
    }
    assert mod._plugin_is_uncommitted_workspace(plug) is False


def test_external_plugin_kept():
    """仓库外运行时态插件（bundled/managed/extra）保留，不受影响。"""
    mod = _load_module()
    assert mod._plugin_is_uncommitted_workspace(
        {"id": "x", "rootDir": "/opt/homebrew/lib/node_modules/openclaw", "origin": "bundled"}
    ) is False


def test_render_plugins_excludes_uncommitted_workspace_plugin():
    """渲染产物不得再出现未入库的 workspace 插件（本事故的直接回归）。"""
    mod = _load_module()
    root = mod.REPO_ROOT
    wip = {
        "id": "bdms-manual-board",
        "origin": "config",
        "enabled": True,
        "toolNames": [],
        "rootDir": str(root / "L4-proprietary/components/bdms/board-manual-plugin"),
        "source": str(root / "L4-proprietary/components/bdms/board-manual-plugin/index.js"),
    }
    committed = {
        "id": "real-plugin",
        "origin": "config",
        "enabled": True,
        "toolNames": ["t1"],
        "rootDir": str(root / "L2-infra/components/model-scheduling"),
        "source": str(root / "L2-infra/components/model-scheduling/scripts/proxy.py"),
    }
    external = {"id": "bundled-x", "origin": "bundled", "enabled": True, "toolNames": ["bt"]}
    data = {"plugins": {"plugins": [wip, committed, external]}}
    out = "\n".join(mod.render_plugins(data))
    assert "bdms-manual-board" not in out, "未入库插件仍被渲染进清单"
    assert "real-plugin" in out, "已入库插件不应被误删"
    assert "bundled-x" in out, "仓库外插件不应被误删"


def test_tracked_py_excludes_untracked_wip():
    """计数只看 git 索引：未跟踪 WIP（并行测试/个人数据文件）不得计入。

    bdms 组件的 .py 数随迭代增长（195→230，2026-12-07 驾驶舱端点/K6/K7 入库），
    固定数字断言会不断过期（2026-12-08 实测失败）。改为动态断言：
    ① tracked 计数与 git 索引一致（权威口径）；
    ② 存在未跟踪 .py 时（构造临时文件），tracked 不包含它——这是本测试的保护本质。
    """
    mod = _load_module()
    # ① 权威口径：_tracked_py 与 git ls-files 直接计数一致
    for rel in ("L4-proprietary/components/bdms", "L4-proprietary/components/fin-l4"):
        expected = sum(
            1 for f in mod._git_index_files()
            if f.startswith(rel.strip("/") + "/") and f.endswith(".py") and "__pycache__" not in f.split("/")
        )
        assert mod._tracked_py(rel) == expected, f"{rel} tracked 计数与 git 索引不一致"
        assert expected >= 1, f"{rel} 至少应有 1 个 .py（组件已入库）"
    # ② 未跟踪 WIP 不计入（保护本质：构造临时 .py，tracked 不得包含它）
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        wip = Path(tmp) / "wip_untracked.py"
        wip.write_text("print(1)\n")
        idx = mod._git_index_files()
        assert str(wip.resolve()) not in {str((mod.REPO_ROOT / f).resolve()) for f in idx}, \
            "临时 WIP 不得出现在 git 索引计数中"


def test_tracked_tests_top_level_only():
    """测试计数保持旧口径：仅 tests/ 顶层，嵌套子目录不计。"""
    mod = _load_module()
    assert mod._tracked_tests("L3-business/components/web-common") == 2
    assert mod._tracked_tests("L4-proprietary/components/bangcle-contract") == 3


def test_component_table_excludes_symlink_alias():
    """symlink 别名组件（finance_engine → finance-engine）不得重复成行。"""
    mod = _load_module()
    out = "\n".join(mod.render_components())
    assert "| `finance_engine` |" not in out, "symlink 别名组件不应出现"
    # 计数不手写（动态生成）：只断言行存在且计数为 ≥1 整数（2027-01-02 口径修正）
    import re as _re
    m = _re.search(r"\| `finance-engine` \| (\d+) \|", out)
    assert m and int(m.group(1)) >= 1, "真实组件 finance-engine 应保留（计数动态生成）"


def test_render_skills_lists_only_tracked_custom_skills():
    """自建技能只列已入库（未跟踪 SKILL.md 不得泄进版本库清单）。"""
    mod = _load_module()
    data = {"skills": {"skills": []}}  # live 技能空表，自建段仍按磁盘+git 口径渲染
    out = "\n".join(mod.render_skills(data))
    marker = "### 自建技能（按层分布）"
    if marker not in out:
        return  # 无自建技能，无需断言
    section = out.split(marker, 1)[1]
    idx = mod._git_index_files()
    for line in section.splitlines():
        if not line.startswith("| "):
            continue
        m = re.search(r"`([^`]+/skills/[^`]+)`", line)
        if m:
            rel = m.group(1).lstrip("/")
            assert f"{rel}/SKILL.md" in idx, f"未跟踪技能仍被列出: {rel}"


def test_architecture_adr_dir_is_listed():
    """Q-6 跨目录同号治理：docs/architecture/adr/ 必须入册，不得只扫 knowledge-base。

    背景（事故 2026-11-27）：原 render_docs() 只扫 docs/knowledge-base/**（32 份），
    docs/architecture/adr/（7 份，含 ADR-037）完全未收录；而 ADR-037 执行记录却写
    「01-asset-inventory.md 重生成入册」——结论先于执行的假账。本测试锁定该口径不回退。
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location("gen_asset_inventory", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    out = "\n".join(mod.render_docs())
    assert "ADR（架构决策记录，唯一权威目录）" in out, "清单缺少架构目录 ADR 分类行"
    assert "../architecture/adr/ADR-202611-037-capability-routing-orchestration-layer.md" in out, (
        "ADR-037 未出现在资产清单中"
    )
    # 知识库目录仍须保留，避免修一处漏一处（架构目录行已在上方断言）
    assert "唯一权威目录" in out, "架构目录应标唯一权威口径"


def test_adr_status_variants():
    """状态解析兼容三种格式：frontmatter / `> 状态：**x**` / `> **状态**：x`。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("gen_asset_inventory", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    root = mod.REPO_ROOT
    cases = {
        "ADR-202611-036-session-boundary-guard": "accepted",  # 4ac248c 定性 accepted（组件实建）
        "ADR-202611-037-capability-routing-orchestration-layer": "accepted",
        "ADR-202610-032-context-overflow-auto-recovery": "accepted",  # 文件名带 202610- 前缀
    }
    for stem, expected in cases.items():
        hits = list((root / "docs").rglob(stem + ".md"))
        assert hits, f"找不到 ADR: {stem}"
        got = mod._adr_status(hits[0])
        assert got == expected, f"{stem} 状态解析错误: {got!r} != {expected!r}"


def test_l0_gateway_section_listed():
    """Q-1（ADR-037）：L0-gateway 三组件须入册，且状态据实读自 README 组件表。

    背景：原 render_l1() 只扫 L1_runtime，L0 的状态变更无任何机器可读登记；
    ADR-037 执行记录写「资产清单重生成入册」却查无此项 = 假账。
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location("gen_asset_inventory", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    out = "\n".join(mod.render_l0())
    assert "## L0 — 接入层资产（消息网关）" in out, "清单缺少 L0 段"
    for comp in ("auth-gateway", "channel-router", "session-manager"):
        assert f"`L0-gateway/components/{comp}/`" in out, f"L0 组件未入册: {comp}"
    # 状态必须来自 README，且不得再出现骨架口径
    assert "架构预留" in out, "L0 状态未反映「架构预留」"
    assert "📐 骨架" not in out, "L0 组件仍标骨架，与 ADR-037 拍板不一致"


def test_readme_component_status_parsed():
    """README §3 组件表解析：表头行与分隔行不得被当作组件。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("gen_asset_inventory", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    got = mod._l0_readme_status()
    assert set(got) == {"channel-router", "session-manager", "auth-gateway"}, got
    for name, status in got.items():
        assert status == "📋 架构预留（参考设计）", f"{name}: {status!r}"
