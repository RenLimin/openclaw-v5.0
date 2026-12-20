#!/usr/bin/env python3
"""
check_quota_and_restore.py — 检查 deepseek 额度是否恢复，恢复则放回 fallback chain

逻辑：
1. 读取 models.yaml，找出 status=exhausted 的 deepseek 模型
2. 对每个 exhausted 模型发最小推理请求（max_tokens=1）
3. 如果成功（200），标记为 active 并加回 fallback chain
4. 如果仍 402，保持 exhausted，等下次检查
5. 更新 routing.yaml 和 models.yaml

用法：python3 check_quota_and_restore.py [--dry-run]
"""

import sys
import os
import json
import yaml
import argparse
import urllib.request
import urllib.error
from datetime import datetime, timezone


def _utc_now_iso() -> str:
    """真 UTC 秒级带时区 ISO8601。禁止 datetime.now() 拼 +00:00（本地时钟被当 UTC）。
    事故 2026-12-02：伪 UTC 把 TTL 时间戳写到未来 8h，unreachable 锁死 ~9h 而非 1h。"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
from pathlib import Path

# 路径配置
BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_YAML = BASE_DIR / "config" / "models.yaml"
ROUTING_YAML = BASE_DIR / "config" / "routing.yaml"
PROXY_URL = "http://127.0.0.1:3000/v1/chat/completions"

# deepseek/longCat 模型在 fallback chain 中的位置定义
# longCat 的 key 通过 ~/.zshenv 注入 proxy 进程,proxy 可读(2026-10-12 实测),
# 配额恢复后可直接放回 fallback chain
DEEPSEEK_FALLBACK_POSITIONS = {
    "coding": [
        (1, "deepseek/deepseek-chat", "L2: DeepSeek V3"),
    ],
    "reasoning": [
        (0, "deepseek/deepseek-reasoner", "L1: DeepSeek R1"),
    ],
    "research": [
        (1, "deepseek/deepseek-chat", "L2: DeepSeek V3"),
    ],
    "compaction_routing": [
        (0, "deepseek/deepseek-reasoner", "L0: DeepSeek R1"),
    ],
}

# longCat 在 fallback chain 中的位置(大 ctx 兜底,保持在链末尾)
LONGCAT_FALLBACK_POSITIONS = {
    "coding": [(4, "longCat/LongCat-2.0", "L5: 超大 ctx 最终兜底 (1M)")],
    "reasoning": [(3, "longCat/LongCat-2.0", "L4: 超大 ctx 文本兜底 (1M)")],
    "research": [(2, "longCat/LongCat-2.0", "L3: 超大 ctx 最终兜底 (1M)")],
    "chat": [(4, "longCat/LongCat-2.0", "L5: 超大 ctx 最终兜底 (1M)")],
    "multimodal": [(4, "longCat/LongCat-2.0", "L5: 超大 ctx 最终兜底 (1M)")],
}

# 需检查配额的 provider + 模型（v1.6 起动态化：从 providers.yaml 读 auto_restore，
# 不再硬编码；下方仅作为 deepseek/longCat 的模型映射表保留）。
PROVIDER_MODEL_MAP = {
    "deepseek": ["deepseek/deepseek-chat", "deepseek/deepseek-reasoner"],
    "longcat": ["longCat/LongCat-2.0"],
    "coding-plan": ["coding-plan/doubao-seed-2-1-turbo", "coding-plan/deepseek-v4-flash-ga-260731"],
    "coding-plan-2": ["coding-plan-2/doubao-seed-2-1-turbo", "coding-plan-2/deepseek-v4-flash-ga-260731"],
}


def _load_providers_yaml() -> dict:
    """读 providers.yaml（v1.6：动态目标来源）。"""
    p = BASE_DIR / "config" / "providers.yaml"
    try:
        return load_yaml(p).get("providers", {}) or {}
    except Exception:
        return {}


def discover_targets(models: list[dict]) -> list[dict]:
    """v1.6 动态发现需检查的 provider：

    - providers.yaml 中 enabled:false 且 auto_restore:true（缺省 true）的 provider
      → 探活成功则自动再准入（拨回 enabled:true）；
    - enabled:true 的 provider 仅在 usage.json 非 healthy（exhausted/unreachable/degraded）
      时纳入恢复检查（healthy 不重复探，避免无谓请求与误报）。
    探测候选模型 = routing.yaml 各 fallback chain 中该 provider 的模型（真实支持的），
    而非 models.yaml 全部 active 模型（后者含 coding plan 不支持的 qwen 等，会 404 误判）。
    返回 [{provider, models:[model_id...], disabled:bool}]。
    """
    providers = _load_providers_yaml()
    routing = load_yaml(BASE_DIR / "config" / "routing.yaml")
    # 收集 routing 链上各 provider 的模型（去重，保持链序）
    chain_models: dict[str, list[str]] = {}
    tr = routing.get("task_routing", {}) or {}
    chains = [v.get("fallback_chain", []) for v in tr.values() if isinstance(v, dict)]
    chains.append((routing.get("compaction_routing", {}) or {}).get("fallback_chain", []))
    for chain in chains:
        for mid in chain or []:
            if "/" not in mid:
                continue
            pfx = mid.split("/", 1)[0]
            chain_models.setdefault(pfx, []).append(mid)

    # usage.json 健康状态
    usage_status: dict[str, str] = {}
    up = BASE_DIR / "config" / "usage.json"
    if up.exists():
        try:
            u = json.loads(up.read_text())
            for pid, pdata in u.get("providers", {}).items():
                usage_status[pid.lower()] = pdata.get("health", {}).get("status", "")
        except Exception:
            pass

    targets = []
    for pid, pconf in providers.items():
        enabled = bool(pconf.get("enabled", False))
        auto_restore = bool(pconf.get("auto_restore", True))  # 缺省 true（owner 2026-12-20 拍板）
        if not enabled and not auto_restore:
            continue  # owner 有意长期停用，不探
        if enabled and usage_status.get(pid.lower(), "healthy") == "healthy":
            continue  # 已健康，无需恢复检查
        mids = chain_models.get(pid, [])
        if not mids:
            # 不在 routing 链上的 provider（如 deepseek 被移出 chain）用模型映射表兜底
            mids = PROVIDER_MODEL_MAP.get(pid.lower(), [])
        if not mids:
            continue
        # 每 provider 只探前 2 个代表模型（同 provider 同配额池，探一个即可判；
        # 取 2 个兼顾主备，避免探全链浪费请求）
        mids = mids[:2]
        targets.append({"provider": pid, "models": mids, "disabled": not enabled})
    return targets


def load_yaml(path: Path) -> dict:
    with open(path, "r") as f:
        return yaml.safe_load(f)


def save_yaml(path: Path, data: dict):
    with open(path, "w") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True)


def _get_api_key(provider: str) -> str:
    """获取 provider API key：环境变量 → ~/.zshenv → auth-profiles.json → openclaw.json。

    与 proxy.get_api_key 同源逻辑，保证探活/恢复判定一致。
    LaunchAgent 启动时 source ~/.zshenv，本脚本作为 cron 子进程时环境不继承，
    需手动解析 ~/.zshenv（key 形如 export LONGCAT_API_KEY=...）。
    """
    env_keys = {
        "deepseek": ["DEEPSEEK_API_KEY"],
        "longcat": ["LONGCAT_API_KEY", "LONGCAT_KEY"],
        "coding-plan": ["ARK_API_KEY", "CODING_PLAN_API_KEY"],
        "coding-plan-2": ["CODING_PLAN_2_API_KEY", "ARK_API_KEY"],
    }
    for k in env_keys.get(provider.lower(), []):
        v = os.environ.get(k, "")
        if v:
            return v

    # 解析 ~/.zshenv（cron 子进程不继承 LaunchAgent 环境）
    zshenv = Path.home() / ".zshenv"
    if zshenv.exists():
        try:
            for line in zshenv.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line.startswith("export "):
                    continue
                body = line[len("export "):].strip()
                if "=" not in body:
                    continue
                k, _, v = body.partition("=")
                v = v.strip().strip('"').strip("'")
                if k in env_keys.get(provider.lower(), []) and v:
                    return v
        except Exception:
            pass

    auth_file = Path.home() / ".openclaw" / "auth-profiles.json"
    if auth_file.exists():
        try:
            auth_data = json.loads(auth_file.read_text())
            for pid, pconf in auth_data.get("profiles", {}).items():
                if pid.lower().startswith(provider.lower()):
                    key = pconf.get("apiKey", "")
                    if key:
                        return key
        except Exception:
            pass

    config_path = Path.home() / ".openclaw" / "openclaw.json"
    if config_path.exists():
        try:
            ocfg = json.loads(config_path.read_text())
            pconf = ocfg.get("models", {}).get("providers", {}).get(provider, {})
            key = pconf.get("apiKey", "")
            if isinstance(key, str) and key and not key.startswith("secretref-"):
                return key
        except Exception:
            pass
    return ""


PROVIDER_BASE_URLS = {
    "deepseek": "https://api.deepseek.com/v1",
    "longcat": "https://api.longcat.chat/openai/v1",
    "coding-plan": "https://ark.cn-beijing.volces.com/api/coding/v3",
    "coding-plan-2": "https://ark.cn-beijing.volces.com/api/coding/v3",
}


def check_model_quota(model_id: str, provider: str) -> tuple[bool, str]:
    """发最小推理请求检查模型是否可用。返回: (is_available, message)。

    直连真实 provider 端点（不经 proxy）——proxy 手动路由失败后会回退到
    自动路由由其他模型兜底，导致 402 被误判为可用。
    背景: 2026-10-12 假阳性 — 3 个模型真实 402，走 proxy 全部误报"额度已恢复"。
    """
    base_url = PROVIDER_BASE_URLS.get(provider.lower(), "")
    if not base_url:
        return False, f"未知 provider: {provider}"
    api_key = _get_api_key(provider)
    if not api_key:
        return False, f"无法获取 {provider} API key"

    payload = {
        "model": model_id.split("/", 1)[-1],  # 直连 API 用 model_id（去掉 provider 前缀）
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 1,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            if "choices" in result:
                return True, "OK"
            else:
                return False, f"unexpected response: {json.dumps(result)[:100]}"
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            err_data = json.loads(body)
            err_msg = err_data.get("error", {}).get("message", str(err_data))
        except Exception:
            err_msg = body[:200]
        return False, f"HTTP {e.code}: {err_msg}"
    except Exception as e:
        return False, str(e)


def restore_deepseek_in_routing(routing: dict) -> list[str]:
    """
    把 deepseek 模型加回 routing.yaml 的 fallback chain。
    返回恢复的模型列表。
    """
    restored = []

    for task_name, positions in DEEPSEEK_FALLBACK_POSITIONS.items():
        if task_name == "compaction_routing":
            # compaction_routing 是特殊结构
            fallback_chain = routing.get("compaction_routing", {}).get("fallback_chain", [])
            for pos, model_id, comment in positions:
                # 检查是否已在 chain 中
                if model_id not in fallback_chain:
                    fallback_chain.insert(pos, model_id)
                    restored.append(f"compaction_routing: {model_id}")
            routing.setdefault("compaction_routing", {})["fallback_chain"] = fallback_chain
        else:
            task = routing.get("task_routing", {}).get(task_name)
            if task is None:
                continue
            fallback_chain = task.get("fallback_chain", [])
            for pos, model_id, comment in positions:
                # 检查是否已在 chain 中
                if model_id not in fallback_chain:
                    fallback_chain.insert(pos, model_id)
                    restored.append(f"{task_name}[{pos}]: {model_id}")
            task["fallback_chain"] = fallback_chain

    return restored


def update_models_status(models: list[dict], model_id: str, status: str):
    """更新 models.yaml 中指定模型的状态"""
    for m in models:
        if m.get("id") == model_id:
            m["status"] = status
            return True
    return False


def enable_provider(provider_id: str) -> bool:
    """v1.6：把 providers.yaml 中指定 provider 的 enabled 行拨回 true。

    精准行级替换（正则锚定 `^  <provider>:` 块内的 enabled 行），
    不做 yaml.dump 全量重写，保留注释/格式。写前读最新文件。
    返回 True=实际改动。
    """
    import re
    p = BASE_DIR / "config" / "providers.yaml"
    try:
        text = p.read_text(encoding="utf-8")
    except Exception:
        return False
    # 定位 provider 块：从 `  <provider>:` 行到下一个 `  <word>:` 顶层键之前
    m = re.search(rf"^(  {re.escape(provider_id)}:\n)(.*?)(?=^  \S|\Z)",
                  text, re.DOTALL | re.MULTILINE)
    if not m:
        print(f"  ⚠️ providers.yaml 未找到 {provider_id} 块")
        return False
    block = m.group(2)
    new_block, n = re.subn(r"^(\s+enabled:\s*)false\b", r"\1true", block, count=1, flags=re.MULTILINE)
    if n == 0:
        # 已是 true 或无 enabled 行（缺省视为 true 语义）
        return False
    new_text = text[:m.start(2)] + new_block + text[m.end(2):]
    p.write_text(new_text, encoding="utf-8")
    print(f"  ✅ providers.yaml {provider_id} enabled: false → true")
    return True


def restore_in_routing(routing: dict, positions: dict) -> list[str]:
    """把模型加回 routing.yaml 的 fallback chain。返回恢复的模型列表。"""
    restored = []

    for task_name, entries in positions.items():
        if task_name == "compaction_routing":
            fallback_chain = routing.get("compaction_routing", {}).get("fallback_chain", [])
            for pos, model_id, comment in entries:
                if model_id not in fallback_chain:
                    fallback_chain.insert(pos, model_id)
                    restored.append(f"compaction_routing: {model_id}")
            routing.setdefault("compaction_routing", {})["fallback_chain"] = fallback_chain
        else:
            task = routing.get("task_routing", {}).get(task_name)
            if task is None:
                continue
            fallback_chain = task.get("fallback_chain", [])
            for pos, model_id, comment in entries:
                if model_id not in fallback_chain:
                    fallback_chain.insert(pos, model_id)
                    restored.append(f"{task_name}[{pos}]: {model_id}")
            task["fallback_chain"] = fallback_chain

    return restored


def update_usage_health(provider: str, status: str, detail: str):
    """更新 usage.json 中 provider 的健康状态（proxy 路由实际读取的文件）。

    proxy 的 _get_provider_health() 以 usage.json health.status 为准:
    exhausted → degraded(链尾) / unreachable → 跳过。恢复配额后必须同步改回,
    否则 proxy 不重启的话状态会一直卡在 exhausted。
    """
    usage_path = Path(__file__).parent.parent / "config" / "usage.json"
    if not usage_path.exists():
        return
    try:
        usage = json.loads(usage_path.read_text())
    except Exception:
        usage = {}
    providers = usage.setdefault("providers", {})
    for pid, pdata in providers.items():
        if pid.lower() == provider.lower():
            pdata.setdefault("health", {})["status"] = status
            pdata["health"]["detail"] = detail
            pdata["health"]["last_checked"] = _utc_now_iso()
            break
    else:
        providers.setdefault(provider, {}).setdefault("health", {})
        providers[provider]["health"] = {
            "status": status,
            "detail": detail,
            "last_checked": _utc_now_iso(),
        }
    usage_path.write_text(json.dumps(usage, indent=2, ensure_ascii=False))


# ── 状态去重（无变化不反馈）──────────────────────────────
def _state_file() -> Path:
    return BASE_DIR / "config" / "quota_state.json"


def _load_prev_sig() -> set:
    try:
        return set(json.loads(_state_file().read_text()).get("exhausted", []))
    except Exception:
        return set()


def _save_sig(exhausted_ids: set):
    try:
        _state_file().write_text(json.dumps(
            {"exhausted": sorted(exhausted_ids),
             "updated": datetime.now().strftime("%Y-%m-%dT%H:%M:%S")},
            ensure_ascii=False, indent=2))
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(description="检查 provider 额度并恢复 fallback chain（v1.6：自动再准入 + 通知）")
    parser.add_argument("--dry-run", action="store_true", help="只检查不修改文件")
    parser.add_argument("--detail", action="store_true",
                        help="详细输出（每日巡检用）：状态无变化也打印")
    args = parser.parse_args()

    import contextlib
    import io
    prev_sig = _load_prev_sig()
    # 执行体照常跑（含恢复写文件），但把输出先截获，按状态决定是否投递
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        new_sig = _run_checks(args)
    _save_sig(new_sig)

    # v1.6：新增耗尽通知（proxy 运行时也会隔离，但无通知；由本巡检补齐）
    newly_exhausted = new_sig - prev_sig
    if newly_exhausted:
        from notify import notify as _notify, format_message as _fmt, EVENT_EXHAUSTED
        for mid in sorted(newly_exhausted):
            prov = mid.split("/", 1)[0] if "/" in mid else mid
            _notify(EVENT_EXHAUSTED,
                    _fmt(EVENT_EXHAUSTED, prov, f"模型 {mid} 额度/订阅不可用，已隔离跳过路由"),
                    event_key=f"exhausted:{mid}")

    changed = new_sig != prev_sig
    text = buf.getvalue().strip()
    # 只有「新增耗尽 / 有恢复」或 --detail 才输出；否则零输出 → cron 自动 suppress
    if (changed or args.detail) and text:
        print(text)
    return 0


def _run_checks(args) -> set:
    """执行检查与恢复，返回当前仍耗尽的模型 id 集合。

    v1.6：目标从 providers.yaml 动态发现（含 enabled:false + auto_restore:true
    的再准入候选），不再硬编码 deepseek/longCat。
    """
    # 1. 加载配置
    models_data = load_yaml(MODELS_YAML)
    routing_data = load_yaml(ROUTING_YAML)
    models = models_data.get("models", [])

    # 2. 动态发现目标 provider（v1.6）
    targets = discover_targets(models)
    if not targets:
        print("✅ 无需检查的 provider（无 enabled:false+auto_restore 且无 exhausted）")
        return set()

    print(f"发现 {len(targets)} 个目标 provider:")
    for t in targets:
        flag = "（disabled→再准入候选）" if t["disabled"] else ""
        print(f"  - {t['provider']} {flag}")

    # 3. 逐个 provider 检查其模型额度（任一个模型可用即视为 provider 可用）
    recovered = []        # [{provider, models:[...]}]
    still_exhausted = []
    reenabled = []        # v1.6：disabled 自动再准入

    for t in targets:
        pid = t["provider"]
        ok_models = []
        for mid in t["models"]:
            print(f"\n检查 {mid} ...")
            is_ok, msg = check_model_quota(mid, pid)
            if is_ok:
                print(f"  ✅ 可用！({msg})")
                ok_models.append(mid)
            else:
                print(f"  ❌ 不可用: {msg}")

        if ok_models:
            if t["disabled"]:
                # v1.6：disabled 但探活成功 → 自动再准入
                reenabled.append({"provider": pid, "models": ok_models})
            else:
                recovered.append({"provider": pid, "models": ok_models})
        else:
            still_exhausted.append({"provider": pid, "models": t["models"]})

    # 4. 恢复逻辑
    if recovered or reenabled:
        print(f"\n--- 恢复 {len(recovered)} 个 + 再准入 {len(reenabled)} 个 ---")

        # 4a. v1.6 disabled 再准入：写回 providers.yaml enabled:true
        for r in reenabled:
            if args.dry_run:
                print(f"  [DRY-RUN] 将 {r['provider']} enabled → true")
            else:
                if enable_provider(r["provider"]):
                    from notify import notify as _notify, format_message as _fmt, EVENT_REENABLED
                    _notify(EVENT_REENABLED,
                            _fmt(EVENT_REENABLED, r["provider"],
                                 f"探活成功（{', '.join(r['models'][:2])}），已自动拨回 enabled:true"),
                            event_key=f"reenabled:{r['provider']}")
                else:
                    print(f"  ⚠️ {r['provider']} enabled 写回失败或已为 true")

        # 4b. 既有 recovered：models.yaml status + usage.json health + routing
        for r in recovered:
            for m in r["models"]:
                if args.dry_run:
                    print(f"  [DRY-RUN] 将 {m} status → active")
                else:
                    update_models_status(models, m, "active")
                    print(f"  ✅ {m} status → active")
            if not args.dry_run:
                update_usage_health(r["provider"], "healthy", "额度恢复 (check_quota_and_restore)")
                print(f"  ✅ {r['provider']} health → healthy")
                from notify import notify as _notify, format_message as _fmt, EVENT_RESTORED
                _notify(EVENT_RESTORED,
                        _fmt(EVENT_RESTORED, r["provider"],
                             f"额度恢复，已放回 fallback chain（{', '.join(r['models'][:2])}）"),
                        event_key=f"restored:{r['provider']}")

        # 4c. routing.yaml fallback chain 恢复
        restored_positions = []
        for r in recovered:
            positions = DEEPSEEK_FALLBACK_POSITIONS if r["provider"].lower() == "deepseek" else LONGCAT_FALLBACK_POSITIONS
            restored_positions += restore_in_routing(routing_data, positions)
        if restored_positions:
            for pos in restored_positions:
                print(f"  ✅ 放回 fallback chain: {pos}")

        if not args.dry_run and recovered:
            save_yaml(MODELS_YAML, models_data)
            save_yaml(ROUTING_YAML, routing_data)
            print(f"\n✅ 配置已更新，proxy config_watcher 将在 ≤10s 内热加载")
        elif args.dry_run:
            print(f"\n[DRY-RUN] 未写入文件")
    else:
        print(f"\n⚠️ 所有目标 provider 仍不可用，保持原状")

    # 5. 汇总
    print(f"\n=== 检查结果 ===")
    print(f"已恢复: {len(recovered)}")
    print(f"再准入: {len(reenabled)}")
    print(f"仍耗尽: {len(still_exhausted)}")
    if still_exhausted:
        print("耗尽 provider:")
        for t in still_exhausted:
            print(f"  - {t['provider']}")

    return {m for t in still_exhausted for m in t["models"]}


if __name__ == "__main__":
    main()
