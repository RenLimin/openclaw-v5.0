#!/usr/bin/env python3
"""
scheduler-guard/audit.py — 调度资产审计

用途：
  核对 manifest.yaml 中登记的每个「自动」脚本是否真的被 launchd/cron 调度。
  输出结构化 JSON + 人类可读报告，供自动处置/人工 review。

背景：
  2026-11-08 — check_quota_and_restore.py 写好但从未被调度，
  只出现在 memory 文档里，导致 deepseek 余额耗尽后永久卡死。
  同类问题不止一处（16 个"自动"脚本仅 1 个被调度）。
  本脚本是「脚本交付 ≠ 机制交付」的系统性防线。

用法：
  python3 audit.py                # 审计并输出报告
  python3 audit.py --json         # 仅输出 JSON
  python3 audit.py --fix          # 对 unscheduled 项生成 plist 草稿（不自动加载）
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

MANIFEST = Path(__file__).parent / "manifest.yaml"
# 能力注册表（调度意图声明面）。scheduler-guard 是 reconciler：
# registry 声明 scheduling: scheduled 的能力，必须在 manifest + launchd 真实接线。
REGISTRY = Path(
    os.environ.get(
        "SCHEDULER_GUARD_REGISTRY",
        str(Path(__file__).parent.parent / "config" / "capability-registry" / "registry.yaml"),
    )
)
# 允许用环境变量覆盖 LaunchAgents 目录（供测试/预演用；生产不设置即为默认值）
LAUNCHAGENTS_DIR = Path(
    os.environ.get("SCHEDULER_GUARD_LAUNCHAGENTS_DIR",
                    str(Path.home() / "Library" / "LaunchAgents"))
)

# 调度意图合法三态（与 capability_registry.SCHEDULING_VALUES 保持同口径）。
SCHEDULING_VALUES = ("on_demand", "scheduled", "event")


def load_manifest() -> dict:
    return yaml.safe_load(MANIFEST.read_text())


def get_loaded_jobs() -> dict:
    """返回 launchctl list 中已加载的 job（label -> 状态）。"""
    try:
        out = subprocess.run(
            ["launchctl", "list"], capture_output=True, text=True, timeout=10
        ).stdout
    except Exception:
        return {}
    jobs = {}
    for line in out.splitlines()[1:]:  # 跳过表头
        parts = line.split("\t")
        if len(parts) >= 3:
            pid, last_exit, label = parts[0], parts[1], parts[2]
            jobs[label] = {"pid": pid, "last_exit": last_exit}
    return jobs


def get_plist_scripts() -> dict:
    """扫描所有 LaunchAgent plist，返回 {脚本名: plist路径}。"""
    mapping = {}
    if not LAUNCHAGENTS_DIR.exists():
        return mapping
    for plist in LAUNCHAGENTS_DIR.glob("*.plist"):
        try:
            out = subprocess.run(
                ["plutil", "-extract", "ProgramArguments", "json", "-o", "-", str(plist)],
                capture_output=True, text=True, timeout=5,
            ).stdout
            args = json.loads(out) if out.strip() else []
            for a in args:
                if isinstance(a, str) and a.endswith((".py", ".sh")):
                    mapping.setdefault(Path(a).name, str(plist))
                # 处理 bash -c "exec ... script.py" 形式
                elif isinstance(a, str) and ".py" in a:
                    for tok in a.split():
                        if tok.endswith((".py", ".sh")):
                            mapping.setdefault(Path(tok).name, str(plist))
        except Exception:
            continue
    return mapping


# ─── plist 卫生检查（2026-11-25 事故沉淀）──────────────────────────────
# 背景：
#   ① launchd 裸环境 PATH 不含 /opt/homebrew/bin，脚本内 subprocess.run(
#      ["openclaw"/"colima"]）直接 FileNotFoundError，两个定时任务静默失败；
#   ② 重构后遗留的 plist 副本引用已不存在的路径（workspace/model-scheduling），
#      不报错、不生效，属“看似已调度”的假象。
# 因此：每个 plist 必须显式声明 EnvironmentVariables.PATH，且引用的脚本路径必须真实存在。

def plist_metadata(plist_path: Path) -> dict:
    """读取 plist 的 ProgramArguments / EnvironmentVariables；解析失败返回 {'error': ...}"""
    meta = {"args": [], "env": {}}
    for key, out_key in (("ProgramArguments", "args"), ("EnvironmentVariables", "env")):
        try:
            out = subprocess.run(
                ["plutil", "-extract", key, "json", "-o", "-", str(plist_path)],
                capture_output=True, text=True, timeout=5,
            ).stdout
            if out.strip():
                meta[out_key] = json.loads(out)
        except Exception as e:
            return {"error": f"{key} 解析失败: {e}"}
    return meta


def _referenced_paths(args: list) -> list[str]:
    """从 ProgramArguments 中提取被引用的脚本路径（仅追踪 .py/.sh/.mjs）。

    兼容两种写法：
      - 直接路径元素：["/opt/homebrew/bin/python3", "/path/x.py"]
      - bash -c 合成串：["bash","-c","source ~/.zshenv; exec /opt/homebrew/bin/python3 /path/x.py"]
    """
    refs = []
    for a in args or []:
        if not isinstance(a, str):
            continue
        for tok in ([a] if a.startswith("/") else a.split()):
            if tok.startswith("/") and tok.endswith((".py", ".sh", ".mjs")):
                refs.append(tok)
    return refs


def _path_via_wrapper(plist_path: Path, args: list) -> bool:
    """判断是否由 OpenClaw service-env wrapper 注入 PATH（合法形态）。

    网关 plist 的形态：ProgramArguments[1] = .../service-env/<label>-env-wrapper.sh，
    且对应 .env 文件内含 `export PATH=`（wrapper 会 source 它）。
    这类由 openclaw gateway install 托管的服务不适用自维护 plist 规则。
    """
    svc_dir = Path.home() / ".openclaw" / "service-env"
    if len(args) < 2:
        return False
    wrapper = str(args[1])
    if "-env-wrapper.sh" not in wrapper:
        return False
    label = Path(plist_path).stem  # ai.openclaw.gateway
    env_file = svc_dir / f"{label}.env"
    if not env_file.is_file():
        return False
    try:
        return "export PATH=" in env_file.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return False


def check_plist_hygiene(plists=None) -> list[dict]:
    """检查 plist 卫生：PATH 声明 + 引用路径存在性。返回问题列表（空=干净）。"""
    targets = list(plists) if plists is not None else sorted(
        LAUNCHAGENTS_DIR.glob("ai.openclaw.*.plist")
    )
    problems = []
    for p in targets:
        meta = plist_metadata(p)
        if meta.get("error"):
            problems.append({"plist": p.name, "kind": "unparsable", "detail": meta["error"]})
            continue
        env = meta.get("env") or {}
        if not env.get("PATH") and not _path_via_wrapper(p, meta.get("args", [])):
            problems.append({
                "plist": p.name, "kind": "missing_path_env",
                "detail": "EnvironmentVariables.PATH 未声明（launchd 裸环境无 /opt/homebrew/bin，"
                          "subprocess 调外部 CLI 会 FileNotFoundError）",
            })
        for rp in _referenced_paths(meta.get("args", [])):
            if not Path(rp).exists():
                problems.append({
                    "plist": p.name, "kind": "stale_reference",
                    "detail": f"引用的脚本路径不存在: {rp}",
                })
    return problems


# ─── 孤儿调度检测（2026-12-01 事故沉淀）────────────────────────────
# 背景：memory-promotion-gate 的 promote.py「建了没接线」——组件闭环验收全绿、
#       资产清单已登记，但**没有 plist 也没有 manifest 条目**。scheduler-guard
#       只审计 manifest 里登记过的脚本，对漏登记对象完全不可见 → 假绿。
#       更糟的是 audit.py 自身也从未登记进 manifest（自审盲区）。
# 因此：反向扫描所有 LaunchAgent plist 引用的脚本，凡 manifest 未登记的一律
#       报 orphan（gateway 的 service-env wrapper 由 openclaw 托管，豁免）。


def find_orphan_scripts() -> list[dict]:
    """发现「被 plist 调度但 manifest 未登记」的脚本。返回问题列表（空=干净）。"""
    manifest = load_manifest()
    manifest_scripts = {Path(e["script"]).name for e in manifest.get("entries", [])}
    orphans = []
    for script_name, plist_path in sorted(get_plist_scripts().items()):
        if script_name in manifest_scripts:
            continue
        if script_name.endswith("-env-wrapper.sh"):
            # OpenClaw gateway install 托管的 service-env wrapper，不适用自维护清单
            continue
        orphans.append({
            "script": script_name,
            "plist": plist_path,
            "kind": "unregistered_schedule",
            "detail": f"脚本被 {plist_path} 调度但未登记进 manifest.yaml "
                      "（人工登记遗漏 → audit 不可见 → 假绿）",
        })
    return orphans


# ─── 调度意图双向对账（2026-12-01 DESIGN-v1.1）─────────────────────────
# v1.0 孤儿检测只抓「有 plist 但没登记」；抓不住「既无 plist 也未登记」的
# memory-promotion 原始事故。此处反向：registry 声明 scheduling: scheduled 的
# 能力 → 必须在 manifest 有 status=scheduled 条目，且该脚本真被 plist 调度且已加载。
# 三缺任一即 intent_not_wired（根治「建了没接线」）。


def load_scheduled_intents(registry_path: Path | None = None) -> list[dict]:
    """读 registry，返回显式声明 scheduling: scheduled 的能力。

    归一口径与 capability_registry 一致：剥 skill- 前缀得资产目录名；
    非法/缺失值按 on_demand 处理（不会凭空把能力升级成需定时）。
    """
    path = registry_path or REGISTRY
    if not path.is_file():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = []
    for c in raw.get("capabilities", []):
        val = str(c.get("scheduling", "") or "").strip().lower()
        if val != "scheduled":
            continue
        cid = str(c.get("id", "")).strip()
        name = cid[len("skill-"):] if cid.startswith("skill-") else cid
        out.append({
            "id": cid,
            "asset": name,
            "label": str(c.get("schedule_label", "") or "").strip(),
        })
    return out


def _script_in_component(script: str, component: str) -> bool:
    """脚本是否归属该资产组件（宽松匹配，兼容多布局）。

    背景（2027-01-02）：原实现只认 `.../components/<component>/`，
    漏掉 `L2-infra/scripts/<component>/` 与 `L2-infra/scripts/<component>.py`
    布局（system-full-audit / maintenance 均如此）→ 误报 intent_not_wired。
    现按「路径任一段命中组件名，或文件名去掉扩展名后等于组件名」判定，
    并对 `-`/`_` 归一（system_full_audit.py ↔ system-full-audit）。
    """
    norm = lambda s: s.replace("-", "_").lower()
    p = Path(script)
    comp = norm(component)
    if norm(p.stem) == comp:
        return True
    for seg in p.parts:
        if norm(seg) == comp:
            return True
    return False


def find_unwired_intents(
    registry_path: Path | None = None,
    manifest: dict | None = None,
    plist_scripts: dict | None = None,
    loaded: dict | None = None,
) -> list[dict]:
    """发现「registry 声明 scheduled 但未真实接线」的能力。返回问题列表（空=干净）。"""
    intents = load_scheduled_intents(registry_path)
    manifest = load_manifest() if manifest is None else manifest
    plist_scripts = get_plist_scripts() if plist_scripts is None else plist_scripts
    loaded = get_loaded_jobs() if loaded is None else loaded
    entries = manifest.get("entries", [])

    problems = []
    for it in intents:
        comp = it["asset"]
        # ① manifest 中该组件下 status=scheduled 的条目
        wired_entries = [
            e for e in entries
            if e.get("status") == "scheduled" and _script_in_component(e["script"], comp)
        ]
        if not wired_entries:
            problems.append({
                "capability": it["id"], "kind": "intent_not_wired",
                "detail": "registry 声明 scheduling: scheduled，但 scheduler-guard manifest "
                          f"中 {comp}/ 下无 status:scheduled 条目（建了没接线）",
            })
            continue
        # ② 该条目脚本必须真被某个 plist 引用且 launchd 已加载
        live = []
        for e in wired_entries:
            sname = Path(e["script"]).name
            plist_path = plist_scripts.get(sname)
            is_loaded = bool(plist_path) and any(
                Path(plist_path).stem in label for label in loaded
            )
            if is_loaded:
                live.append(sname)
        if not live:
            problems.append({
                "capability": it["id"], "kind": "intent_not_wired",
                "detail": f"registry 声明 scheduled 且 manifest 已登记 {comp}/，但脚本无 "
                          "plist 引用或 launchd 未加载（声明 ≠ 实际接线）",
            })
    return problems


def find_failed_jobs(manifest: dict | None = None, loaded: dict | None = None) -> list[dict]:
    """发现「manifest 声明 scheduled 且已加载，但上次退出码非 0」的假接线。

    背景（2026-12-28 oa-sync）：任务被 launchctl 加载、manifest 登记、intent 对账全绿，
    但每日 exit 1——scheduler-guard 只验加载/登记不验退出码，缺陷长期不可见。
    口径：仅查 status:scheduled 条目；last_exit 为 "-"（未运行过）不报；非 0 一律报。
    """
    manifest = load_manifest() if manifest is None else manifest
    loaded = get_loaded_jobs() if loaded is None else loaded
    problems = []
    self_label = "ai.openclaw.scheduler-guard"
    for entry in manifest.get("entries", []):
        if entry.get("status") != "scheduled":
            continue
        sname = Path(entry["script"]).name
        plist_path = entry.get("plist") or ""
        label = Path(plist_path).stem if plist_path else ""
        if not label:
            continue
        # 自指排除（2027-01-02）：audit.py 自身的上次退出码就是本次运行的退出码，
        # 拿它当输入会自锁（本次 exit1 → 下次必报自己 → 永久红）。
        # 自指判定权归 audit 自身运行结果（见 main 末尾自愈重置），不在此处报。
        if label == self_label:
            continue
        job = loaded.get(label)
        if not job:
            continue
        last_exit = str(job.get("last_exit", "-")).strip()
        # 仅报「本应运行却已死」：pid 为 "-" 表示 launchd 未在跑该 job；
        # 若 pid 非 "-"（如 KeepAlive 常驻 daemon 正运行），last_exit 只是上次退出
        # 的遗留码，不能当故障（否则 SIGTERM=143 等良性重启会被误报，门禁被 --no-verify 绕过）。
        if str(job.get("pid", "-")).strip() != "-":
            continue
        if last_exit in ("-", "", "0"):
            continue
        # 设计内退出码白名单（manifest allowed_exit_codes）：
        # 如 bclass_daily cookie 失效显式 exit 2 交 error-scan，非故障。
        try:
            allowed = [str(c) for c in (entry.get("allowed_exit_codes") or [])]
        except Exception:
            allowed = []
        if last_exit in allowed:
            continue
        problems.append({
            "script": entry["script"],
            "label": label,
            "last_exit": last_exit,
            "kind": "job_failed",
            "detail": f"{label} 已加载但上次退出码={last_exit}（假接线："
                      "加载/登记≠跑通，需查日志定位）",
        })
    return problems


def audit() -> dict:
    manifest = load_manifest()
    loaded = get_loaded_jobs()
    plist_scripts = get_plist_scripts()

    results = []
    for entry in manifest.get("entries", []):
        script = entry["script"]
        script_name = Path(script).name
        declared_status = entry.get("status", "unscheduled")
        declared_plist = entry.get("plist")

        # 实际检测
        actual_plist = plist_scripts.get(script_name)
        is_loaded = any(
            actual_plist and Path(actual_plist).stem in label
            for label in loaded
        ) if actual_plist else False

        # 状态判定
        if actual_plist and is_loaded:
            actual_status = "scheduled"
        elif actual_plist:
            actual_status = "plist_exists_not_loaded"
        elif declared_status == "manual_only":
            # manual_only: 声明为手动/被其他调度覆盖，无需 plist
            actual_status = "manual_only"
        else:
            actual_status = "unscheduled"

        # 一致性：声明与实际相符，或声明 manual_only（允许无 plist）
        consistent = (declared_status == actual_status) or (
            declared_status == "manual_only"
        )

        results.append({
            "script": script,
            "script_name": script_name,
            "declared_status": declared_status,
            "declared_plist": declared_plist,
            "actual_status": actual_status,
            "actual_plist": actual_plist,
            "loaded": is_loaded,
            "consistent": consistent,
            "note": entry.get("note", ""),
        })

    hygiene = check_plist_hygiene()
    orphans = find_orphan_scripts()
    unwired = find_unwired_intents(
        manifest=manifest, plist_scripts=plist_scripts, loaded=loaded
    )
    failed_jobs = find_failed_jobs(manifest=manifest, loaded=loaded)

    return {
        "total": len(results),
        "scheduled": sum(1 for r in results if r["actual_status"] == "scheduled"),
        "unscheduled": sum(1 for r in results if r["actual_status"] == "unscheduled"),
        "plist_not_loaded": sum(1 for r in results if r["actual_status"] == "plist_exists_not_loaded"),
        "inconsistent": sum(1 for r in results if not r["consistent"]),
        "hygiene_problems": hygiene,
        "orphan_scripts": orphans,
        "unwired_intents": unwired,
        "failed_jobs": failed_jobs,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description="调度资产审计")
    parser.add_argument("--json", action="store_true", help="仅输出 JSON")
    parser.add_argument("--fix", action="store_true", help="对 unscheduled 项生成 plist 草稿")
    args = parser.parse_args()

    report = audit()

    # 门禁语义（对 --json 与报告模式一致生效）：有问题即非零退出。
    # 定时任务 ai.openclaw.scheduler-guard 用 `--json > audit-latest.json`，
    # 若此处无条件 return 0，则 launchctl last_exit 永远为 0，门禁形同虚设。
    blocking = bool(report.get("hygiene_problems")) \
        or report["inconsistent"] > 0 \
        or report["unscheduled"] > 0 \
        or len(report.get("orphan_scripts") or []) > 0 \
        or len(report.get("unwired_intents") or []) > 0 \
        or len(report.get("failed_jobs") or []) > 0

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 1 if blocking else 0

    print("=" * 60)
    print("调度资产审计报告")
    print("=" * 60)
    print(f"总计: {report['total']} | 已调度: {report['scheduled']} | "
          f"未调度: {report['unscheduled']} | plist未加载: {report['plist_not_loaded']} | "
          f"不一致: {report['inconsistent']}")
    print()

    orph = report.get("orphan_scripts") or []
    if orph:
        print(f"⚠️  孤儿调度（被 plist 引用但 manifest 未登记）: {len(orph)}")
        for o in orph:
            print(f"  [{o['kind']}] {o['script']} <- {o['plist']}")
        print()
    else:
        print("✅ 无孤儿调度（所有 plist 引用均已在 manifest 登记）\n")

    unwired = report.get("unwired_intents") or []
    if unwired:
        print(f"⚠️  调度意图未接线（registry 声明 scheduled 但无 manifest/plist/未加载）: {len(unwired)}")
        for u in unwired:
            print(f"  [{u['kind']}] {u['capability']}: {u['detail']}")
        print()
    else:
        print("✅ 调度意图对账通过（registry 声明 scheduled 的能力均已真实接线）\n")

    failed = report.get("failed_jobs") or []
    if failed:
        print(f"⚠️  已加载但上次退出码非 0（假接线）: {len(failed)}")
        for fj in failed:
            print(f"  [{fj['kind']}] {fj['label']} last_exit={fj['last_exit']} "
                  f"({Path(fj['script']).name})")
        print()
    else:
        print("✅ 已加载定时任务上次退出码均为 0（无假接线）\n")

    hyg = report.get("hygiene_problems") or []
    if hyg:
        print("⚠️  plist 卫生问题（PATH 缺失 / 引用失效）:")
        for h in hyg:
            print(f"  [{h['kind']}] {h['plist']}: {h['detail']}")
        print()
    else:
        print("✅ plist 卫生检查通过（PATH 已声明、引用路径均存在）\n")

    for r in report["results"]:
        icon = "✅" if r["actual_status"] == "scheduled" else "❌"
        print(f"{icon} {r['script_name']}")
        print(f"   声明: {r['declared_status']} | 实际: {r['actual_status']}")
        if r["actual_plist"]:
            print(f"   plist: {r['actual_plist']}")
        if r["note"]:
            print(f"   备注: {r['note']}")
        print()

    # --- 自愈：本次运行成功则重置自身 label 的 last_exit ---
    # 背景（2027-01-02）：audit 的上次退出码会留在 launchctl 状态里，
    # 自身 exit1 会让下一轮 failed_jobs 自锁误报。成功运行后 kickstart -k 自身，
    # 把 last_exit 归零；失败则不动（保留真故障信号）。
    if not blocking and not args.json:
        try:
            subprocess.run(
                ["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/ai.openclaw.scheduler-guard"],
                capture_output=True, timeout=15,
            )
            print("✅ 自愈：已重置 ai.openclaw.scheduler-guard 的 last_exit")
        except Exception as e:
            print(f"⚠️  自愈 kickstart 失败（不影响门禁结果）: {e}")

    if args.fix:
        print("=" * 60)
        print("生成 plist 草稿（未自动加载）")
        print("=" * 60)
        for r in report["results"]:
            if r["actual_status"] == "unscheduled":
                plist_name = f"ai.openclaw.{r['script_name'].replace('.py','').replace('.sh','')}.plist"
                print(f"\n# {r['script_name']} → ~/Library/LaunchAgents/{plist_name}")
                print(f"# 脚本: {r['script']}")
                print(f"# 备注: {r['note']}")

    # 与上方同一套判定，避免两条路径口径不一
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
