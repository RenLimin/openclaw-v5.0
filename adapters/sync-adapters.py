#!/usr/bin/env python3
"""sync-adapters.py — 跨 AI 系统入口生成器（v8.0 中性投影层）

设计：docs/architecture/v8/03-l1-runtime-abstraction.md §8（适配槽生成器）
原则（03 §8.3 硬约束）：
- 幂等：重复执行输出一致；生成物纳入 git，diff 非空即告警
- 最小补丁：每系统差异补丁只补「系统特有入口」，不复制规则正文
- 禁 symlink：Windows 检出（core.symlinks=false）与写工具拒写穿 symlink → 用 import
- 降级必披露：能力不支持时输出降级声明，禁静默

用法：
  python3 adapters/sync-adapters.py            # 生成全部入口（dry-run 默认）
  python3 adapters/sync-adapters.py --write    # 实际写入
  python3 adapters/sync-adapters.py --check    # 只校验漂移（CI/门禁用）

规则单点：AGENTS.md（中性总纲）→ 各系统入口投影，入口文件不复制正文。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENTS_MD = REPO_ROOT / "AGENTS.md"
SKILLS_SRC = [
    REPO_ROOT / "L2-infra" / "skills",
    REPO_ROOT / "L3-business" / "skills",
    REPO_ROOT / "L4-proprietary" / "skills",
]
AGENTS_SKILLS_DST = REPO_ROOT / ".agents" / "skills"

# 各系统入口定义（03 §8.2 映射表）
ENTRIES = {
    "claude": {"path": REPO_ROOT / "CLAUDE.md", "kind": "import"},
    "codex": {"path": REPO_ROOT / "codex" / "AGENTS.md", "kind": "section"},
    "gemini": {"path": REPO_ROOT / "gemini" / "settings.json", "kind": "json"},
    "workbuddy": {"path": REPO_ROOT / "workbuddy" / "instructions.md", "kind": "text"},
    "cursor": {"path": REPO_ROOT / ".cursor" / "rules" / "AGENTS.mdc", "kind": "section"},
    "openai": {"path": REPO_ROOT / "openai" / "skills" / "README.md", "kind": "manifest"},
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def generate_claude() -> str:
    """CLAUDE.md：首行 @AGENTS.md import（import 优先于 symlink，Windows 安全）"""
    return "# @AGENTS.md\n\n# Claude Code 入口（生成物，勿手改）\n# 规则单点：AGENTS.md。本文件仅做 import 投影。\n"


def generate_codex() -> str:
    """Codex 分级入口 codex/AGENTS.md（≤32KiB，程序化抽取常驻核心段）。

    背景（2027-01-02）：AGENTS.md 本体 89KiB > Codex 32KiB 预算，
    此前仅输出降级声明。现按 03 §8.2「常驻内联 + 按需引用」落地分级：
    - 常驻：导航/规范速查/重复规则/Memory/开发铁律/红线/工具策略/交付验收/反馈规范/安全提交
    - 按需：其余事故案例与专题段（列引用清单，不复制正文）
    抽取是**程序化**的（按段标题切源文件），不手抄，保证与源一致。
    """
    lines = AGENTS_MD.read_text(encoding="utf-8").split("\n")

    def find(prefix: str) -> int:
        for i, l in enumerate(lines):
            if l.startswith(prefix):
                return i
        raise ValueError(f"段未找到: {prefix}")

    # 常驻段（标题, 结束标题）——按源文件实际标题锚定
    core = [
        ("## v8.0 架构导航", "## 子进程执行规范"),          # 导航+速查+重复规则
        ("## Memory", "## 开发流程铁律"),                  # Memory
        ("## 开发流程铁律", "## Red Lines"),               # 铁律
        ("## Red Lines", "## Existing Solutions Preflight"),  # 红线
        ("## 工具策略", "## 长任务隔离"),                  # 工具策略
        ("## 交付验收方法", "## Agent 反馈规范"),           # 交付验收 7 步
        ("## Agent 反馈规范", "## 交付质量反馈闭环"),       # 反馈规范
        ("## 统一安全提交规则", "## 会话清理红线"),         # 统一安全提交
    ]
    body: list[str] = []
    for start, end in core:
        a, b = find(start), find(end)
        body.extend(lines[a:b])

    header = (
        "# Codex 入口（生成物，勿手改）\n"
        "# 由 adapters/sync-adapters.py 从 AGENTS.md 程序化抽取常驻核心段生成。\n"
        "# 完整规则单点：仓库根 AGENTS.md（本文件为 Codex 32KiB 预算分级视图）。\n"
        "# 按需引用（未内联）：事故案例全文 / 长任务隔离 / 网络代理 / GitHub 凭据链路 /\n"
        "#   异常自动处置 / Heartbeats / 资产检索前置 / skill-sync 镜像 / 会话清理 等，\n"
        "#   见 AGENTS.md 对应 ## 段。\n"
    )
    return header + "\n" + "\n".join(body).rstrip() + "\n"


def generate_codex_declaration() -> str:
    """Codex 分级入口健康声明（供 --check 输出，不写盘）。

    2027-01-02：AGENTS.md 本体 89KiB 超 32KiB，已落地分级入口 codex/AGENTS.md。
    声明改为校验**分级入口体积**是否 ≤32KiB（而非本体），并披露按需引用段。
    """
    path = REPO_ROOT / "codex" / "AGENTS.md"
    if not path.is_file():
        return "[degrade] Codex: 分级入口 codex/AGENTS.md 不存在（需 --write 生成）"
    kb = path.stat().st_size / 1024
    if path.stat().st_size > 32768:
        return f"[degrade] Codex: 分级入口 {kb:.0f}KiB > 32KiB——需精简常驻段，见 03 §8.2"
    return f"Codex: 分级入口 codex/AGENTS.md（{kb:.0f}KiB，预算内；本体 89KiB 按需引用）"


def generate_gemini() -> str:
    """Gemini CLI settings.json：context.fileName 引用 AGENTS.md（勿同时列 GEMINI.md 防双载）"""
    return json.dumps(
        {"context": {"fileName": ["AGENTS.md"]}, "generated_by": "sync-adapters.py"},
        indent=2,
    ) + "\n"


def generate_workbuddy() -> str:
    """WorkBuddy instructions.md：自定义指令文本投影（私有 frontmatter 待实测）"""
    return "# WorkBuddy 入口（生成物）\n# 规则单点：AGENTS.md。能力差异见 03 §8.4 降级表。\n"


def generate_cursor() -> str:
    """Cursor .cursor/rules/*.mdc：章节拆分（原生直读）"""
    return "---\ndescription: AGENTS.md 投影（生成物，勿手改）\nglobs: **/*\n---\n\n# 规则单点：AGENTS.md（中性总纲）。详见仓库根 AGENTS.md。\n"


def generate_openai() -> str:
    """OpenAI skills/*.md：SKILL.md 打包清单（插件生态不稳定，仅技能上传）"""
    skills = sorted(p.name for src in SKILLS_SRC for p in src.glob("*/SKILL.md"))
    return f"# OpenAI Skills 上传清单（生成物）\n# 共 {len(skills)} 个层内 skill。插件生态不稳定，仅做技能上传。\n"


def sync_agents_skills(write: bool) -> list[str]:
    """把层内 32 个 SKILL.md 投影到 .agents/skills/（复制正文——SKILL.md 是技能本体）"""
    changed = []
    for src in SKILLS_SRC:
        for skill_md in sorted(src.glob("*/SKILL.md")):
            name = skill_md.parent.name
            dst = AGENTS_SKILLS_DST / name / "SKILL.md"
            content = skill_md.read_text()
            if write:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists() or dst.read_text() != content:
                    dst.write_text(content)
                    changed.append(f"{name}/SKILL.md")
            else:
                if not dst.exists() or dst.read_text() != content:
                    changed.append(f"{name}/SKILL.md (dry-run)")
    return changed


def main() -> int:
    ap = argparse.ArgumentParser(description="跨 AI 系统入口生成器（v8.0 中性投影）")
    ap.add_argument("--write", action="store_true", help="实际写入（默认 dry-run）")
    ap.add_argument("--check", action="store_true", help="只校验漂移（有变更即 rc=1）")
    args = ap.parse_args()

    drift = []

    # 0) Codex 分级声明（校验分级入口体积，不阻断）
    codex_decl = generate_codex_declaration()
    if codex_decl.startswith("[degrade]"):
        drift.append(codex_decl[10:])
    else:
        print(codex_decl)

    # 1) 各系统入口
    for name, ent in ENTRIES.items():
        gen = globals().get(f"generate_{name}")
        if not gen:
            print(f"[degrade] {name}: 生成器未实现（降级声明）")
            drift.append(f"{name}: 未实现")
            continue
        content = gen()
        path = ent["path"]
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists() or path.read_text() != content:
                path.write_text(content)
                drift.append(f"{name}: 写入 {path.relative_to(REPO_ROOT)}")
        else:
            if not path.exists() or path.read_text() != content:
                drift.append(f"{name}: 漂移（{path.relative_to(REPO_ROOT)}）")

    # 2) .agents/skills 投影
    skill_changes = sync_agents_skills(args.write)
    drift.extend(skill_changes)

    # 3) 汇总
    if args.check:
        if drift:
            print(f"❌ 漂移 {len(drift)} 项：")
            for d in drift:
                print(f"   - {d}")
            return 1
        print("✅ 无漂移（生成物与源一致）")
        return 0

    if args.write:
        print(f"✅ 写入完成，变更 {len(drift)} 项")
        for d in drift:
            print(f"   - {d}")
    else:
        print(f"dry-run：{len(drift)} 项漂移（用 --write 写入）" if drift else "✅ 无漂移")
        for d in drift:
            print(f"   - {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
