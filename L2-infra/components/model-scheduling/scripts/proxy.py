#!/usr/bin/env python3
"""model-scheduling 代理服务 — 接收请求,路由到最优 provider。

启动: python3 proxy.py [--host 127.0.0.1] [--port 3000]
"""

import argparse
import asyncio
import hashlib
import json
import logging
import os
import sys
from pathlib import Path

import aiohttp

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from config_watcher import ConfigWatcher
from throttle import GlobalGate

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(SCRIPT_DIR.parent / "logs" / "model-scheduling.log", encoding="utf-8"),
    ]
)
logger = logging.getLogger("model-scheduling.proxy")

watcher = ConfigWatcher(str(SCRIPT_DIR.parent / "config"))


def _utc_now_iso() -> str:
    """返回【真 UTC】秒级带时区 ISO8601（如 2026-12-02T03:10:00+00:00）。

    事故 2026-12-02：旧代码用 ``time.strftime("...+00:00")`` —— strftime 取的是
    本地时钟（北京 UTC+8），却硬把后缀标成 ``+00:00``（UTC），于是时间戳被写到
    「未来 8 小时」。``_get_provider_health`` 的 ``age_seconds > 3600`` 永不成立，
    DNS 闪断后被标记的 unreachable 实际锁死约 9 小时（设计仅 1h）；期间两个火山
    账号全被过滤，fallback 链只剩 longCat，其 402 后无模型可切 → 新会话前端报 402。
    必须用带 timezone.utc 的真 UTC，禁止再用本地时钟拼 ``+00:00``。
    """
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ─── 任务分类 ───
TASK_KEYWORDS = {
    "multimodal": ["图片","图像","image","picture","photo","截图","看图","读图",
                   "视频","video","帧","frame","画面",
                   "识别","ocr","OCR","文字识别",
                   "描述图片","描述图","图里有","这张图","这张照片",
                   "视觉","vision","多模态","multimodal"],
    "coding": ["代码","code","函数","function","class","debug","调试","重构","refactor",
               "修复","fix","bug","编程","git","commit","review","python","javascript",
               "typescript","java","sql","api","接口","测试","test","deploy","写一个","实现"],
    "reasoning": ["推理","reasoning","架构","architecture","设计","design","方案","solution",
                  "策略","strategy","决策","decision","深度","deep","复杂","complex","评估","evaluate",
                  "分析","analyze","比较","compare"],
    "research": ["搜索","search","研究","research","总结","summarize","文档","document",
                 "网络","web","最新","latest","新闻","news","查找","find","查一下"],
}

def classify_task(messages: list[dict]) -> str:
    last_user_msg = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            content = msg.get("content", "")
            if isinstance(content, str):
                last_user_msg = content
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        last_user_msg += part.get("text", "")
            break
    # 检查消息中是否包含图片/视频附件(多模态输入检测)
    has_media = False
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict):
                    if part.get("type") in ("image_url", "image", "video", "video_url"):
                        has_media = True
                        break
                    # 检查 base64 或 data URL 形式的图片
                    if part.get("type") == "text" and "data:image" in str(part.get("text", "")):
                        has_media = True
                        break
        if has_media:
            break

    msg_lower = last_user_msg.lower()
    
    # 2026-11-10 修复: 带媒体附件不再无条件判 multimodal。
    # 旧逻辑: has_media → 直接 multimodal,导致「带图问代码/推理」类请求被 image 能力
    # 过滤后链里只剩 cp2 turbo(唯一声明 image 的快模型),cp2 配额耗尽即全链空。
    # 现在: 先看文本意图,只有确实在「看/识别/描述图」时才判 multimodal。
    MEDIA_TASK_KEYWORDS = ["图片","图像","看图","读图","截图","这张图","这张照片",
                           "图里有","画面","帧","识别","ocr","文字识别","描述图",
                           "image","picture","photo","vision","multimodal","识别一下"]
    is_media_task = any(kw in msg_lower for kw in MEDIA_TASK_KEYWORDS)
    if has_media and is_media_task:
        return "multimodal"
    
    for task_type in ["multimodal", "coding", "reasoning", "research"]:
        for kw in TASK_KEYWORDS[task_type]:
            if kw in msg_lower:
                return task_type
    # 带图但文本意图不明确 → 仍按 multimodal(保守,避免文本模型丢图上下文)
    if has_media:
        return "multimodal"
    return "chat"

# ─── Provider 健康状态 ───
# ─── 429 错误分类 ───
# 火山的 429 有两种语义完全不同的子类(2026-11-10 实测):
#   AccountQuotaExceeded  — 账号月配额耗尽,重试无意义 → 按 exhausted 处理(1h TTL 自愈)
#   RequestBurstTooFast   — 突发限流,短暂退让即可恢复 → 不标记,继续 fallback
# 旧逻辑把两者混为一谈: 月配额耗尽时每次请求都白撞一次才 fallback;
# 突发限流时又可能误标 exhausted 把整个 provider 隔离 1 小时。
QUOTA_ERROR_CODES = {"accountquotaexceeded", "insufficient_quota", "quotaexceeded",
                     "insufficientbalance", "insufficient_balance", "arrears",
                     "accountbalanceinsufficient", "monthly_usage_quota",
                     "exceededthemonthly", "balanceinsufficient"}


def classify_429(error_text: str) -> str:
    """判定 429 错误文本属于「配额耗尽」还是「限流」。

    返回 "quota" 或 "ratelimit"。无法识别时保守返回 "ratelimit"
    (限流可重试,误判为 quota 会把整个 provider 隔离 1h)。
    """
    text = (error_text or "").lower().replace(" ", "_")
    for code in QUOTA_ERROR_CODES:
        if code in text:
            return "quota"
    return "ratelimit"


HEALTH_TTL_SECONDS = 3600  # exhausted/unreachable 默认冷却时长（旧数据兼容）

# ─── v1.5: 错误分类常量 ───
STRUCTURAL_ERROR_CODES_400 = {"invalidsubscription", "subscription", "expired",
                              "invalid_api_key", "auth_failed", "model_not_found"}
STRUCTURAL_ERROR_CODES_403 = {"quota", "permission", "forbidden", "insufficient_privilege"}
STRUCTURAL_ERROR_CODES_404 = {"model not found", "invalid model", "model does not exist"}


def classify_error(status_code: int, error_text: str = "") -> str:
    """统一错误分类：把 HTTP 状态码 + 错误文本映射到隔离语义。

    返回值:
      - success              : 成功
      - exhausted            : 配额/余额耗尽（长期,长冷却,跳过路由）
      - rate_limit           : 突发限流（短暂退让,不隔离）
      - structural_failure   : 订阅/密钥/权限/模型不存在（结构性,隔离）
      - network_upstream     : 服务端侧网络故障（502/504,长冷却）
      - network_link         : 链路侧网络故障（DNS/TCP 拒绝,短冷却）
      - upstream_error       : 服务端偶发错误（500等,不隔离,仅 fallback）
      - unknown              : 未知/不处理
    """
    if status_code == 200:
        return "success"

    text = (error_text or "").lower()

    if status_code == 402:
        return "exhausted"

    if status_code == 429:
        return "exhausted" if classify_429(error_text) == "quota" else "rate_limit"

    if status_code == 401:
        return "structural_failure"

    if status_code == 400:
        # 仅当 body 含结构性关键词时才隔离；普通参数错误不归因 provider
        for kw in STRUCTURAL_ERROR_CODES_400:
            if kw in text.replace(" ", "_") or kw in text:
                return "structural_failure"
        return "unknown"

    if status_code == 403:
        for kw in STRUCTURAL_ERROR_CODES_403:
            if kw in text:
                return "structural_failure"
        # 403 不含配额/权限关键词 → 当限流处理
        return "rate_limit"

    if status_code == 404:
        for kw in STRUCTURAL_ERROR_CODES_404:
            if kw in text:
                return "structural_failure"
        return "unknown"

    if status_code in (502, 504):
        return "network_upstream"

    if 500 <= status_code < 600:
        return "upstream_error"

    return "unknown"


def classify_network_error(error_name: str) -> str:
    """aiohttp 网络异常名称 → 故障侧。

    DNS / TCP 连接拒绝 / 连接重置 = 链路侧（短冷却）
    读超时 / 服务器超时 / 代理错误 = 服务端侧（长冷却）
    """
    name = (error_name or "").lower()
    link_markers = ("dns", "connecterror", "connection refused",
                    "connection reset", "nodename", "servname", "getaddrinfo")
    if any(m in name for m in link_markers):
        return "network_link"
    if "timeout" in name or "timed_out" in name or "serverdisconnected" in name:
        return "network_upstream"
    # 其他网络异常默认按链路侧处理（保守：宁可短冷却）
    return "network_link"


def _health_age_seconds(last_checked: str) -> float | None:
    """解析健康状态时间戳，返回距现在的秒数；无法解析返回 None。"""
    if not last_checked:
        return None
    try:
        from datetime import datetime, timezone
        t = datetime.fromisoformat(last_checked)
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        import time as _time
        return _time.time() - t.timestamp()
    except (ValueError, TypeError):
        return None


def _write_provider_health(provider_id: str, status: str, detail: str,
                            cooldown: int | None = None,
                            escalation_level: int = 0,
                            strip_manual: bool = False) -> bool:
    """把 provider 健康状态写入 usage.json(大小写不敏感匹配)。

    新增 v1.5 参数:
      cooldown: 冷却时长（秒），None 用默认 HEALTH_TTL_SECONDS
      escalation_level: 连续失败升级层级
      strip_manual: True 时清除 manual 标记（保护期结束后正式隔离用）

    exhausted 时钟策略（修复 2026-12-02 二次缺陷）：
    - TTL 内重复 402 → 冻结 last_checked（防时钟被反复刷新导致 1h 自愈永不到达）；
    - 超 TTL 后那次【新鲜试探】再撞 402 → 刷新时钟到现在，开启新一轮冷却。
    """
    usage_path = Path(__file__).parent.parent / "config" / "usage.json"
    cd = cooldown if cooldown is not None else HEALTH_TTL_SECONDS
    try:
        usage = json.loads(usage_path.read_text()) if usage_path.exists() else {}
        providers = usage.setdefault("providers", {})
        for pid, pdata in providers.items():
            if pid.lower() == provider_id.lower():
                h = pdata.setdefault("health", {})
                # 冻结逻辑：exhausted/exhausted 且 TTL 内不刷时钟（用分级 cooldown 判定）
                if status == "exhausted" and h.get("status") == "exhausted":
                    prev_cd = int(h.get("cooldown", HEALTH_TTL_SECONDS))
                    age = _health_age_seconds(h.get("last_checked", ""))
                    if age is not None and age <= prev_cd:
                        logger.info(f"Provider {provider_id} 仍 {detail}, 冷却期内保持 exhausted (last_checked 不刷新, {max(0, int(prev_cd - age))}s 后再试探)")
                        return True
                    logger.info(f"Provider {provider_id} 超冷却新鲜试探仍 {detail}, 重启 {cd}s 冷却时钟")
                h["status"] = status
                h["detail"] = detail
                h["last_checked"] = _utc_now_iso()
                h["cooldown"] = cd
                h["escalation_level"] = escalation_level
                if strip_manual:
                    h.pop("manual", None)
                    h.pop("manual_until", None)
                usage_path.write_text(json.dumps(usage, indent=2, ensure_ascii=False))
                logger.info(f"Provider {provider_id} 标记 {status} (cooldown={cd}s, esc={escalation_level}): {detail}")
                return True
        # 新建条目
        new_health = {
            "status": status,
            "detail": detail,
            "last_checked": _utc_now_iso(),
            "cooldown": cd,
            "escalation_level": escalation_level,
        }
        providers[provider_id] = {"health": new_health}
        usage_path.write_text(json.dumps(usage, indent=2, ensure_ascii=False))
        logger.info(f"Provider {provider_id} 新建并标记 {status} (cooldown={cd}s): {detail}")
        return True
    except Exception as e:
        logger.warning(f"写入 provider 健康状态失败: {e}")
        return False


def _get_provider_health(provider_id: str) -> str:
    """从 usage.json 获取 provider 健康状态(大小写不敏感)。

    TTL 自动降级(v1.5 支持分级冷却):
    - exhausted/unreachable: 超 cooldown → 降级 unknown 重新试探
      cooldown 缺省 = HEALTH_TTL_SECONDS(3600)，DNS 瞬断类可能只有 300s
    - degraded/healthy: 不受 TTL 影响
    """
    import time as _time
    usage_data = watcher.get("usage.json") if hasattr(watcher, "get") else {}
    providers = usage_data.get("providers", {})
    now = _time.time()
    for pid, pdata in providers.items():
        if pid.lower() == provider_id.lower():
            health = pdata.get("health", {})
            status = health.get("status", "")
            last_checked = health.get("last_checked", "")
            # v1.5: 读取分级冷却；旧数据无 cooldown 走默认 3600s
            cooldown = int(health.get("cooldown", HEALTH_TTL_SECONDS))

            # exhausted → 跳过路由 + TTL 自愈
            if status == "exhausted":
                if last_checked:
                    try:
                        from datetime import datetime, timezone
                        checked_time = datetime.fromisoformat(last_checked)
                        if checked_time.tzinfo is None:
                            checked_time = checked_time.replace(tzinfo=timezone.utc)
                        age_seconds = now - checked_time.timestamp()
                        if age_seconds > cooldown:
                            logger.info(f"Provider {provider_id} exhausted 已超 {cooldown}s 冷却，自动降级为 unknown 重新试探")
                            return "unknown"
                    except (ValueError, TypeError):
                        pass
                logger.debug(f"Provider {provider_id} exhausted，跳过路由")
                return "unreachable"
            # unreachable → TTL 自动降级
            if status == "unreachable" and last_checked:
                try:
                    from datetime import datetime, timezone
                    checked_time = datetime.fromisoformat(last_checked)
                    if checked_time.tzinfo is None:
                        checked_time = checked_time.replace(tzinfo=timezone.utc)
                    age_seconds = now - checked_time.timestamp()
                    if age_seconds > cooldown:
                        logger.info(f"Provider {provider_id} unreachable 已超 {cooldown}s 冷却，自动降级为 unknown")
                        return "unknown"
                except (ValueError, TypeError):
                    pass
            return status
    return ""


def _is_manual_protected(provider_id: str) -> bool:
    """检查 provider 是否处于人工保护期内。

    保护期内: 自动反馈最多降级到 degraded，不能直接 unreachable/exhausted。
    """
    usage_data = watcher.get("usage.json") if hasattr(watcher, "get") else {}
    providers = usage_data.get("providers", {})
    import time as _time
    now = _time.time()
    for pid, pdata in providers.items():
        if pid.lower() != provider_id.lower():
            continue
        h = pdata.get("health", {})
        if not h.get("manual"):
            return False
        manual_until = h.get("manual_until", "")
        if not manual_until:
            return False
        try:
            from datetime import datetime, timezone
            t = datetime.fromisoformat(manual_until)
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            return now < t.timestamp()
        except (ValueError, TypeError):
            return False
    return False

def _provider_block_reason(provider_id: str, providers_config: dict) -> str | None:
    """provider 级不可用原因；None 表示可尝试。

    与 fallback 链准入口径保持一致（enabled + 健康状态），避免两处逻辑漂移。
    2026-11-25: 手动指定模型的路径此前完全绕过该检查，导致余额耗尽的 provider
    仍被反复直撞 402（deepseek 当日两次均属此类）。
    """
    provs = (providers_config or {}).get("providers", {}) or {}
    pconf = {k.lower(): v for k, v in provs.items()}.get(str(provider_id).lower(), {})
    if not pconf.get("enabled", False):
        return "provider 已禁用"
    health = _get_provider_health(provider_id)
    if health in ("unreachable", "exhausted"):
        return f"provider 健康状态 {health}"
    return None


# ─── 模型选择(返回 chain 列表) ───
def estimate_tokens(request: dict) -> int:
    """粗估请求 token 数（中文 ~1.5 字/token，英文 ~4 字符/token）。"""
    try:
        n = 0
        for msg in request.get("messages", []):
            content = msg.get("content", "")
            if isinstance(content, list):
                for item in content:
                    if isinstance(item, dict):
                        t = item.get("text", "")
                        n += len(t) * (1.5 if any('\u4e00' <= ch <= '\u9fff' for ch in t) else 0.25)
                        # 图片按 ~1.5k tokens 估
                        if item.get("type") in ("image_url", "image"):
                            n += 1500
            elif isinstance(content, str):
                n += len(content) * (1.5 if any('\u4e00' <= ch <= '\u9fff' for ch in content) else 0.25)
        return int(n)
    except Exception:
        return 0


def build_fallback_chain(task_type: str, est_tokens: int = 0) -> list[dict]:
    """根据任务类型构建 fallback 模型链,过滤不可用项。

    est_tokens > 0 时,过滤掉 context_window < est_tokens 的模型(上下文感知路由)。
    """
    routing = watcher.get("routing.yaml")
    models_config = watcher.get("models.yaml")
    providers_config = watcher.get("providers.yaml")
    task_routing = routing.get("task_routing", {})
    config = task_routing.get(task_type, task_routing.get("chat", {}))
    fallback_chain_refs = config.get("fallback_chain", [])
    models = {m["id"]: m for m in models_config.get("models", [])}
    provider_confs = providers_config.get("providers", {})
    # 建立大小写不敏感的 provider 查找映射
    provider_confs_lower = {k.lower(): v for k, v in provider_confs.items()}
    required_input_types = config.get("requires_input_types", [])

    chain = []
    # 大上下文兜底: 估算超过 200k 时,确保链里有 longCat(1M ctx) 兜底
    # 背景: 2026-09-28 事故 — 234k 请求估算在 doubao 阈值下,真实编码超限,
    #       chat 链无 longCat,全链失败 → 503。任何链都应有大 ctx 兜底。
    if est_tokens > 200000:
        LONGCAT_ID = "longCat/LongCat-2.0"
        if LONGCAT_ID not in fallback_chain_refs:
            fallback_chain_refs = fallback_chain_refs + [LONGCAT_ID]
            logger.info(f"大上下文({est_tokens} tokens): 链末尾追加 longCat 兜底")
    for model_ref in fallback_chain_refs:
        model = models.get(model_ref)
        if not model or model.get("status") != "active":
            continue
        # provider 必须启用(大小写不敏感)
        provider_id = model.get("provider", "")
        pconf = provider_confs_lower.get(provider_id.lower(), {})
        if not pconf.get("enabled", False):
            continue
        # provider 健康状态 unreachable/exhausted → 跳过
        # 2026-11-08: exhausted 也跳过(旧逻辑仅排链尾,导致全链不可用时反复撞 402)
        health = _get_provider_health(provider_id)
        if health in ("unreachable", "exhausted"):
            continue
        # 能力匹配检查
        model_input_types = set(model.get("input_types", ["text"]))
        if any(t not in model_input_types for t in required_input_types):
            continue
        # 上下文感知: 估算 token 超过模型窗口 → 跳过(避免 400 exceed max tokens)
        if est_tokens > 0:
            ctx = model.get("context_window", 262144)
            if est_tokens > ctx * 0.9:  # 留 10% 余量给输出
                continue
        # degraded → 标记,后续排到链末尾
        if health == "degraded":
            chain.append({"model": model, "_degraded": True})
        else:
            chain.append({"model": model, "_degraded": False})
    # 排序: healthy 在前, degraded 在后(保持各自原有顺序)
    chain.sort(key=lambda x: x.get("_degraded", False))
    result = [x["model"] for x in chain]

    # 修复(2026-09-28): ctx 过滤后链空 → 放宽重建(不过滤 ctx)
    # 背景: 1.05M tokens 会话把 longCat(1M) 也过滤掉 → 空链 → 503。
    # 宁可让最大的模型硬试(可能被 provider 截断),不可直接 503。
    # P7 修复(2026-11-08): 放宽时【能力匹配仍保留】——结构性不可能
    # (如 multimodal 需要 image,longCat 仅 text)不因 ctx 放宽而豁免;
    # longCat 兜底插入前检查能力 + provider 健康,避免每次请求先打
    # 一个必然失败的模型再 fallback。
    if not result and est_tokens > 0:
        logger.warning(f"ctx 过滤后链空({est_tokens} tokens), 放宽 ctx 过滤重建链")
        result = build_fallback_chain(task_type, 0)
        # 能力过滤不因放宽而豁免
        if required_input_types:
            result = [
                m for m in result
                if all(t in set(m.get("input_types", ["text"]))
                       for t in required_input_types)
            ]
        # 大 ctx 优先: 按 context_window 降序
        result.sort(key=lambda m: -m.get("context_window", 0))
        # longCat(1M) 不在链里 → 作为大 ctx 兜底插入（能力 + 健康检查）
        LONGCAT_ID = "longCat/LongCat-2.0"
        all_ids = [m["id"] for m in result]
        if LONGCAT_ID not in all_ids:
            models_config = watcher.get("models.yaml")
            for m in models_config.get("models", []):
                if m["id"] != LONGCAT_ID or m.get("status") != "active":
                    continue
                m_types = set(m.get("input_types", ["text"]))
                if required_input_types and any(
                    t not in m_types for t in required_input_types
                ):
                    logger.warning(
                        f"longCat 兜底跳过: 能力不匹配 {required_input_types}"
                    )
                    break
                if _get_provider_health("longCat") == "unreachable":
                    logger.warning("longCat 兜底跳过: provider unreachable")
                    break
                if result:
                    # 链内已有窗口足够模型时,兜底放末尾(优先走 healthy 快模型)
                    result.append(m)
                else:
                    result.insert(0, m)
                break
    return result

def select_model(task_type: str) -> dict | None:
    """兼容旧接口: 返回 chain 第一个模型。"""
    chain = build_fallback_chain(task_type)
    if chain:
        return chain[0]
    # 兜底: 所有 active 模型按 priority（稳定排序: priority → id）
    models_config = watcher.get("models.yaml")
    models = {m["id"]: m for m in models_config.get("models", [])}
    for model in sorted(models.values(), key=lambda m: (m.get("priority", 99), m.get("id", ""))):
        if model.get("status") == "active":
            return model
    return None


# ─── v1.3 per-provider 并发上限（主次模型溢出）───
# 设计: DESIGN-DETAIL-v1.3-concurrency-cap.md
# 在 v1.2 spread 之前做硬约束：在途 >= cap 的 provider 整体移到链尾，
# 使链首段 = 仍有空位的 provider（保留原 priority 顺序），交给 spread 在其中分散。

def _apply_capacity_cap(chain: list, gate, providers_config: dict) -> list:
    """把已满 provider 的模型整体移到链尾（稳定分区，不改组内顺序）。

    - 前半段: held < cap 的 provider 的模型（按链原顺序 = priority 顺序）
    - 后半段: held >= cap 的 provider 的模型（仅在全满时兜底）
    cap 关闭 / 无 gate → 原样返回（= v1.2 行为）。
    """
    if gate is None or providers_config is None:
        return chain
    routing = watcher.get("routing.yaml") or {}
    cap_cfg = routing.get("concurrency_cap", {}) or {}
    if not cap_cfg.get("enabled", False):
        return chain
    if not chain:
        return chain
    available: list = []
    full: list = []
    for model in chain:
        pid = model.get("provider", "")
        cap = gate.provider_cap_for(pid, providers_config)
        held = gate.provider_held(pid)
        if held >= cap:
            full.append(model)
        else:
            available.append(model)
    return available + full


# ─── v1.2 会话感知分散路由 ───
# 设计: DESIGN-DETAIL-v1.2-session-spread.md
# 粘性 key 用 W3C Trace Context 的 trace-id（OpenAI/JS SDK 自动携带，已实测）:
#   traceparent: 00-<32hex trace-id>-<16hex span-id>-01
# 同回合请求流同 trace-id → 同起点（稳定）；不同回合/会话不同 trace-id → 自动分散。

def _extract_spread_key(headers: dict, request: dict) -> str:
    """按配置的 sticky_key_sources 顺序提取粘性 key（取第一个非空）。"""
    routing = watcher.get("routing.yaml")
    spread_cfg = routing.get("session_spread", {})
    if not spread_cfg.get("enabled", False):
        return ""
    sources = spread_cfg.get("sticky_key_sources", [])
    for src in sources:
        if "header" in src:
            hname = src["header"].lower()
            val = headers.get(hname, "")
            if not val:
                continue
            if hname == "traceparent":
                # 格式 00-<traceid>-<spanid>-01 → 取 trace-id 段；畸形则跳过此源
                parts = val.split("-")
                if len(parts) >= 2 and len(parts[1]) == 32:
                    return parts[1]
                continue
            return val
        if "body_field" in src:
            fname = src["body_field"]
            val = request.get(fname, "")
            if val:
                return str(val)
    return ""


def _sticky_start_index(key: str, chain_len: int) -> int:
    """稳定 hash → 链起点。空 key 返回 0（= v1.1 确定性首项）。"""
    if not key or chain_len <= 1:
        return 0
    digest = hashlib.md5(key.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % chain_len


def _spread_chain(chain: list, key: str, gate) -> list:
    """粘性起点 + 轻量 least-busy 重排链首。

    - 粘性: hash(key) % len(chain) 决定起点，旋转链使起点居首；
    - least-busy: 在链前半段窗口内选 inflight 最少的模型移到首位；
      （保留高优先级模型大致在前，同时把流量从排队严重的模型上引开）
    - 空 key / 链太短 / 配置关闭 → 原样返回（= v1.1 行为）。
    """
    routing = watcher.get("routing.yaml")
    spread_cfg = routing.get("session_spread", {})
    if not spread_cfg.get("enabled", False):
        return chain
    if not chain or len(chain) < spread_cfg.get("min_chain_length", 3):
        return chain
    mode = spread_cfg.get("mode", "sticky_hash_least_busy")
    start = _sticky_start_index(key, len(chain))
    rotated = chain[start:] + chain[:start]
    if mode == "sticky_hash_least_busy" and key and gate is not None:
        window_ratio = spread_cfg.get("least_busy_window_ratio", 0.5)
        window = max(1, int(len(rotated) * window_ratio))
        window = min(window, len(rotated))
        head = rotated[:window]
        least = min(
            head,
            key=lambda m: gate.inflight_for(m.get("provider", "")),
        )
        idx = rotated.index(least)
        if idx > 0:
            rotated = [rotated[idx]] + rotated[:idx] + rotated[idx + 1:]
    return rotated


def select_model(task_type: str, spread_key: str = "", gate=None) -> dict | None:
    """返回 chain 第一个模型（v1.2: 支持会话感知分散）。"""
    chain = build_fallback_chain(task_type)
    if chain:
        chain = _spread_chain(chain, spread_key, gate)
        return chain[0]
    # 兜底: 所有 active 模型按 priority（稳定排序: priority → id）
    models_config = watcher.get("models.yaml")
    models = {m["id"]: m for m in models_config.get("models", [])}
    for model in sorted(models.values(), key=lambda m: (m.get("priority", 99), m.get("id", ""))):
        if model.get("status") == "active":
            return model
    return None

# ─── API Key 获取 ───
def get_api_key(provider_id: str) -> str:
    """获取 provider API key。

    优先级:
    1. 环境变量(LaunchAgent 启动时已 source ~/.zshenv)
    2. auth-profiles.json(OpenClaw 认证配置)
    3. openclaw.json provider 配置(SecretRef 除外)

    注意: 不直接读取 ~/.zshenv,因为 LaunchAgent 已保证环境变量注入。
    """
    env_keys = {
        "coding-plan": ["ARK_API_KEY", "VOLCENGINE_API_KEY", "CODING_PLAN_API_KEY"],
        "coding-plan-2": ["CODING_PLAN_2_API_KEY", "ARK_API_KEY_2", "CODING_PLAN_API_KEY_2"],
        "longcat": ["LONGCAT_API_KEY", "LONGCAT_KEY"],
        "deepseek": ["DEEPSEEK_API_KEY"],
    }
    # 1. 环境变量(LaunchAgent source ~/.zshenv 后可用)
    # 大小写不敏感查找(provider 可能是 longCat/longcat/LONGCAT)
    matched_keys = []
    for k, v in env_keys.items():
        if k.lower() == provider_id.lower():
            matched_keys = v
            break
    for env_key in matched_keys:
        val = os.environ.get(env_key, "")
        if val:
            return val

    # 2. auth-profiles.json
    auth_file = Path.home() / ".openclaw" / "auth-profiles.json"
    if auth_file.exists():
        try:
            auth_data = json.loads(auth_file.read_text())
            for pid, pconf in auth_data.get("profiles", {}).items():
                if pid.startswith(provider_id):
                    key = pconf.get("apiKey", "")
                    if key:
                        return key
        except Exception:
            pass

    # 3. openclaw.json(非 SecretRef)
    config_path = Path.home() / ".openclaw" / "openclaw.json"
    if config_path.exists():
        try:
            ocfg = json.loads(config_path.read_text())
            providers = ocfg.get("models", {}).get("providers", {})
            pconf = providers.get(provider_id, {})
            key = pconf.get("apiKey", "")
            if isinstance(key, str) and key and not key.startswith("secretref-"):
                return key
        except Exception:
            pass

    logger.error(f"无法获取 {provider_id} API key")
    return ""

# ─── HTTP 服务 ───

# ─── Embedding 速率限制（模块级全局）───
_EMBEDDING_PROVIDER = "coding-plan"
_EMBEDDING_BASE_URL = "https://ark.cn-beijing.volces.com/api/coding/v3"
_EMBEDDING_MAX_BATCH = 10  # 火山 API 单批上限
_EMBEDDING_MIN_INTERVAL = 2.0  # 全局最小请求间隔(秒)
_embedding_last_request_time = [0.0]
_embedding_lock = asyncio.Lock()


class ProxyHandler:
    def __init__(self):
        self.request_count = 0
        self.error_count = 0
        # v1.5: 失败按类别分桶计数（网络 / structural）
        self._fail_streak: dict[str, dict[str, int]] = {}  # {provider: {kind: count}}
        # 上一次快速复测时间（防止每次失败都打探测请求）
        self._last_rapid_retry: dict[str, float] = {}
        self.session = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(limit=10)
        )
        # v1.1：跨会话错峰闸门（KI-01/KI-02）。配置缺失/关闭即旁路，行为退回 v1.0
        self.gate = GlobalGate(watcher.get("routing.yaml"), watcher.get("providers.yaml"))

    # ─── v1.5 配置读取 ───
    def _cfg(self):
        """获取 v1.5 相关配置（config.yaml → auto_quarantine + network_resilience + manual_override）。"""
        cfg = watcher.get("config.yaml") if hasattr(watcher, "get") else {}
        aq = cfg.get("auto_quarantine", {})
        nr = cfg.get("network_resilience", {})
        mo = cfg.get("manual_override", {})
        return {
            "structural_threshold": int(aq.get("structural_failure_threshold", 3)),
            "network_threshold": int(nr.get("network_fail_threshold", 3)),
            "rapid_retry_seconds": float(nr.get("rapid_retry_seconds", 30)),
            "rapid_retry_timeout": float(nr.get("rapid_retry_timeout_seconds", 5)),
            "cooldown_dns": int(nr.get("cooldown_dns_seconds", 300)),
            "cooldown_upstream": int(nr.get("cooldown_upstream_seconds", 1800)),
            "cooldown_escalate": int(nr.get("cooldown_escalate_seconds", 3600)),
            "never_isolate_last": bool(nr.get("never_isolate_last_provider", True)),
            "manual_protection": bool(mo.get("enabled", True)),
            "manual_protection_seconds": int(mo.get("default_protection_seconds", 1800)),
            "allow_downgrade_to_degraded": bool(mo.get("allow_downgrade_to_degraded", True)),
            "_enabled": bool(aq.get("enabled", True)),
        }

    def _streak(self, provider_id: str, kind: str) -> int:
        return self._fail_streak.setdefault(provider_id, {}).get(kind, 0)

    def _inc_streak(self, provider_id: str, kind: str) -> int:
        d = self._fail_streak.setdefault(provider_id, {})
        d[kind] = d.get(kind, 0) + 1
        return d[kind]

    def _reset_streak(self, provider_id: str, kind: str | None = None):
        if kind:
            if provider_id in self._fail_streak:
                self._fail_streak[provider_id].pop(kind, None)
        else:
            self._fail_streak.pop(provider_id, None)

    # ─── v1.5 统一健康反馈入口 ───
    def _mark_provider_success(self, provider_id: str):
        """成功后：清零所有失败计数，清零 escalation。"""
        self._reset_streak(provider_id)

    def _record_failure(self, provider_id: str, kind: str, error_detail: str = ""):
        """统一记录失败并决定是否隔离。

        kind: structural_failure / network_link / network_upstream / exhausted / rate_limit
        """
        cfg = self._cfg()
        if not cfg["_enabled"]:
            return

        if kind in ("rate_limit", "upstream_error", "unknown"):
            # 这些不隔离，只 fallback
            return

        if kind == "exhausted":
            # 直接标记（402 / 429 quota）
            self._do_isolate(provider_id, "exhausted", error_detail or "配额耗尽",
                             cooldown=HEALTH_TTL_SECONDS, escalation_level=0)
            return

        if kind == "structural_failure":
            streak = self._inc_streak(provider_id, "structural")
            threshold = cfg["structural_threshold"]
            if streak >= threshold:
                self._do_isolate(provider_id, "exhausted",
                                 f"连续 {streak} 次结构性失败 ({error_detail[:50]}) → 隔离",
                                 cooldown=HEALTH_TTL_SECONDS)
                self._reset_streak(provider_id, "structural")
            return

        # network_link / network_upstream
        streak = self._inc_streak(provider_id, "network")
        threshold = cfg["network_threshold"]
        # 前 threshold-1 次：尝试快速复测（30s 内已测过则跳过）
        if streak < threshold:
            self._maybe_rapid_retry(provider_id, kind)
            return

        # 第 threshold 次：已复测确认（前两次已触发复测）→ 隔离
        # 先判断是否最后可用 provider
        if cfg["never_isolate_last"] and self._is_last_available_provider(provider_id):
            self._do_isolate(provider_id, "degraded",
                             f"最后可用 provider，网络故障降级 degraded 不剔除 ({error_detail[:50]})",
                             cooldown=cfg["cooldown_dns"] if kind == "network_link" else cfg["cooldown_upstream"])
        else:
            cooldown = cfg["cooldown_dns"] if kind == "network_link" else cfg["cooldown_upstream"]
            esc = self._get_escalation_level(provider_id)
            if esc >= 1:
                cooldown = cfg["cooldown_escalate"]
            detail = f"连续 {streak} 次{'链路侧' if kind == 'network_link' else '服务端侧'}网络失败 → 自动标记"
            self._do_isolate(provider_id, "unreachable", detail,
                             cooldown=cooldown, escalation_level=esc + 1)
        self._reset_streak(provider_id, "network")

    def _handle_network_failure(self, provider_id: str, kind: str):
        """网络失败处理（给测试 & 上层调用的入口）。kind = network_link / network_upstream。"""
        self._record_failure(provider_id, kind, "network failure")

    def _mark_structural_failure(self, provider_id: str):
        """结构性失败处理（给测试 & 上层调用的入口）。"""
        self._record_failure(provider_id, "structural_failure", "structural failure")

    def _do_isolate(self, provider_id: str, target_status: str, detail: str,
                    cooldown: int = 3600, escalation_level: int = 0):
        """执行实际隔离写入。若处于人工保护期，降级为 degraded（而非直接 unreachable/exhausted）。"""
        cfg = self._cfg()
        # 人工保护期：最多降 degraded
        if cfg["manual_protection"] and target_status in ("unreachable", "exhausted") \
                and _is_manual_protected(provider_id):
            if cfg["allow_downgrade_to_degraded"]:
                logger.warning(f"Provider {provider_id} 在人工保护期内，失败降级为 degraded（不直接 {target_status}）")
                _write_provider_health(provider_id, "degraded",
                                       f"保护期内降级（原 {target_status}: {detail[:60]}）",
                                       cooldown=cooldown, escalation_level=escalation_level)
            else:
                logger.warning(f"Provider {provider_id} 在人工保护期内，拒绝自动标记 {target_status}")
            return
        _write_provider_health(provider_id, target_status, detail,
                               cooldown=cooldown, escalation_level=escalation_level)

    def _maybe_rapid_retry(self, provider_id: str, kind: str):
        """前 N-1 次网络失败后，若在 rapid_retry_seconds 内未测过则快速复测。
        复测成功 → 清零 streak；失败 → 不动作，等下一次失败累积到阈值。
        """
        import time as _t
        cfg = self._cfg()
        now = _t.time()
        last = self._last_rapid_retry.get(provider_id, 0)
        if now - last < cfg["rapid_retry_seconds"]:
            return  # 冷却内，不重复打
        self._last_rapid_retry[provider_id] = now
        # 异步复测（fire and forget，不阻塞当前请求）
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.ensure_future(self._async_rapid_retry(provider_id, kind))
        except Exception:
            pass

    async def _async_rapid_retry(self, provider_id: str, kind: str):
        """异步执行快速复测。成功则清零 streak。"""
        ok = await self._rapid_retry_probe(provider_id)
        if ok:
            logger.info(f"Provider {provider_id} 快速复测成功（{kind}），清零失败计数")
            self._reset_streak(provider_id, "network")
        else:
            logger.debug(f"Provider {provider_id} 快速复测仍失败（{kind}）")

    async def _rapid_retry_probe(self, provider_id: str) -> bool:
        """快速复测：最小 GET /models 请求，超时 5s。成功返回 True。"""
        providers_config = watcher.get("providers.yaml") if hasattr(watcher, "get") else {}
        pconf = {}
        for pid, c in providers_config.get("providers", {}).items():
            if pid.lower() == provider_id.lower():
                pconf = c
                break
        base_url = pconf.get("base_url", "")
        if not base_url:
            return False
        api_key = get_api_key(provider_id)
        if not api_key:
            return False
        cfg = self._cfg()
        timeout = aiohttp.ClientTimeout(total=cfg["rapid_retry_timeout"])
        url = base_url.rstrip("/") + "/models"
        try:
            async with self.session.get(url, headers={"Authorization": f"Bearer {api_key}"},
                                        timeout=timeout) as r:
                return r.status == 200
        except Exception:
            return False

    def _get_escalation_level(self, provider_id: str) -> int:
        """读取当前 escalation 级别。"""
        usage_data = watcher.get("usage.json") if hasattr(watcher, "get") else {}
        for pid, pdata in usage_data.get("providers", {}).items():
            if pid.lower() == provider_id.lower():
                return int(pdata.get("health", {}).get("escalation_level", 0))
        return 0

    def _is_last_available_provider(self, provider_id: str) -> bool:
        """检查该 provider 是否是『配置中启用 + 健康状态非 unreachable/exhausted』的唯一候选。

        注意：这是一个『尽力而为』的检查——在隔离前预判，避免把最后一个可用的也干掉导致全链空。
        """
        providers_config = watcher.get("providers.yaml") if hasattr(watcher, "get") else {}
        count = 0
        for pid, pconf in providers_config.get("providers", {}).items():
            if not pconf.get("enabled", False):
                continue
            h = _get_provider_health(pid)
            if h in ("unreachable", "exhausted"):
                if pid.lower() == provider_id.lower():
                    # 这个 provider 本身就是挂的，不算可用
                    continue
                continue
            count += 1
            if count > 1:
                return False
        # count <= 1 时：如果它就是那个可用的 → True
        return count <= 1

    # ─── 旧方法兼容（保持外部接口） ───
    def _mark_provider_failure(self, provider_id: str, status_code: int):
        """兼容旧调用：502/504 走 network_upstream 分类。"""
        kind = classify_error(status_code, "")
        if kind == "network_upstream":
            self._record_failure(provider_id, "network_upstream", f"HTTP {status_code}")


    async def handle_request(self, reader, writer):
        try:
            request_line = await reader.readline()
            if not request_line:
                return
            parts = request_line.decode().strip().split(" ")
            if len(parts) < 2:
                return
            method, path = parts[0], parts[1]

            headers = {}
            while True:
                line = await reader.readline()
                if line == b"\r\n" or not line:
                    break
                if b":" in line:
                    key, _, val = line.decode().partition(":")
                    headers[key.strip().lower()] = val.strip()

            content_length = int(headers.get("content-length", 0))
            if content_length > 0:
                try:
                    body = await asyncio.wait_for(
                        reader.readexactly(content_length), timeout=30.0
                    )
                except (asyncio.TimeoutError, asyncio.IncompleteReadError) as e:
                    logger.error(f"读取 body 失败: {e} (expected {content_length} bytes)")
                    await self._send_error(400, f"Body read error: {e}", writer)
                    return
            else:
                body = b""

            if path in ("/v1/chat/completions", "/chat/completions") and method == "POST":
                await self._handle_chat(body, writer, headers)
            elif path in ("/v1/embeddings", "/embeddings") and method == "POST":
                await self._handle_embeddings(body, writer)
            elif path in ("/v1/models", "/models") and method == "GET":
                await self._handle_models(writer)
            elif path == "/health" and method == "GET":
                await self._handle_health(writer)
            else:
                await self._send_error(404, "Not Found", writer)

        except Exception as e:
            logger.error(f"请求处理失败: {e}")
            self.error_count += 1
            try:
                await self._send_error(500, str(e)[:200], writer)
            except Exception:
                pass
        finally:
            writer.close()

    async def _handle_embeddings(self, body: bytes, writer):
        """处理 embedding 请求 — 分片转发到火山 coding-plan。"""
        global _embedding_last_request_time
        self.request_count += 1
        try:
            request = json.loads(body)
        except json.JSONDecodeError as e:
            logger.error(f"Embedding JSON decode failed: {e}")
            await self._send_error(400, "Invalid JSON", writer)
            return

        inputs = request.get("input", [])
        if not inputs:
            await self._send_error(400, "Empty input", writer)
            return

        model = request.get("model", "doubao-embedding-vision-251215")
        logger.info(f"Embedding request: {len(inputs)} inputs, model={model}")

        # 获取 API key
        api_key = get_api_key(_EMBEDDING_PROVIDER)
        if not api_key:
            await self._send_error(500, "Cannot get coding-plan API key", writer)
            return

        # 分片处理（火山限 10 条/批）
        all_embeddings = []
        total_usage = {"prompt_tokens": 0, "total_tokens": 0}
        try:
            for batch_start in range(0, len(inputs), _EMBEDDING_MAX_BATCH):
                batch = inputs[batch_start:batch_start + _EMBEDDING_MAX_BATCH]
                payload = json.dumps({"model": model, "input": batch})

                # 全局速率限制：确保请求间隔 >= EMBEDDING_MIN_INTERVAL
                async with _embedding_lock:
                    import time as _time
                    now = _time.monotonic()
                    elapsed = now - _embedding_last_request_time[0]
                    wait = _EMBEDDING_MIN_INTERVAL - elapsed
                    if wait > 0:
                        await asyncio.sleep(wait)
                    _embedding_last_request_time[0] = _time.monotonic()

                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                url = f"{_EMBEDDING_BASE_URL}/embeddings"
                async with self.session.post(url, headers=headers, data=payload.encode()) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        logger.error(f"Embedding batch {batch_start} error: {resp.status} {error_text[:200]}")
                        await self._send_error(resp.status, error_text[:500], writer)
                        return
                    result = await resp.json()

                if "data" in result:
                    for item in result["data"]:
                        all_embeddings.append(item)
                    usage = result.get("usage", {})
                    total_usage["prompt_tokens"] += usage.get("prompt_tokens", 0)
                    total_usage["total_tokens"] += usage.get("total_tokens", 0)
                else:
                    logger.error(f"Embedding batch {batch_start} error: {result}")
                    await self._send_error(502, f"Provider error: {result.get('error', {}).get('message', 'unknown')}", writer)
                    return

                logger.debug(f"Batch {batch_start}-{batch_start + len(batch) - 1} OK")
        except Exception as e:
            logger.error(f"Embedding forwarding failed: {e}")
            await self._send_error(500, str(e)[:200], writer)
            return

        # 构造 OpenAI-compatible 响应
        response_data = {
            "object": "list",
            "data": [
                {"object": "embedding", "embedding": item["embedding"], "index": idx}
                for idx, item in enumerate(all_embeddings)
            ],
            "model": model,
            "usage": total_usage,
        }
        resp_body = json.dumps(response_data).encode()
        header = (
            f"HTTP/1.1 200 OK\r\n"
            f"Content-Type: application/json\r\n"
            f"Content-Length: {len(resp_body)}\r\n"
            f"Connection: close\r\n\r\n"
        )
        writer.write(header.encode() + resp_body)
        await writer.drain()
        logger.info(f"Embedding response: {len(all_embeddings)} vectors, {total_usage['total_tokens']} tokens")

    async def _handle_chat(self, body: bytes, writer, headers: dict | None = None):
        """处理 chat 请求 — 路由 + 转发。headers 用于 v1.2 会话感知分散路由。"""
        headers = headers or {}
        self.request_count += 1
        logger.debug(f"RAW body first 300 bytes: {body[:300]}")
        try:
            request = json.loads(body)
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode failed: {e}. Body length={len(body)}, first 200: {body[:200]}")
            await self._send_error(400, "Invalid JSON", writer)
            return

        messages = request.get("messages", [])
        stream = request.get("stream", False)
        task_type = classify_task(messages)
        # v1.1：输入 token 估算提前——手动路由与自动路由的准入都要用
        est = estimate_tokens(request)

        # P1 修复: 用户手动指定模型时优先使用(不覆盖)
        user_model = request.get("model", "")
        providers_config = watcher.get("providers.yaml")
        if user_model and user_model not in ("coding-plan/auto", "auto", "model-scheduling/auto"):
            # 手动指定了具体模型 → 直接用，不走自动路由
            models_config = watcher.get("models.yaml")
            model_map = {m["id"]: m for m in models_config.get("models", [])}
            target = model_map.get(user_model)
            if target:
                provider_id = target.get("provider", "")
                provider_conf = providers_config.get("providers", {}).get(provider_id, {})
                # v1.2：手动指定也要过 provider 级准入——与 fallback 链同口径
                # （enabled + 健康状态）。此前此处完全绕过，余额耗尽的 provider
                # 仍被反复直撞 402（deepseek 11-25 两次均属此类）。
                block_reason = _provider_block_reason(provider_id, providers_config)
                if block_reason or target.get("status") != "active":
                    why = block_reason or f"模型状态 {target.get('status')}"
                    logger.warning(f"手动路由被拒: {user_model} → {why}；转自动路由")
                else:
                    # v1.3: 手动指定同样受 per-provider 并发上限约束；
                    # 该账号已满 → 不超卖，转自动路由（自动路由会溢出到次账号）。
                    cap_cfg_m = watcher.get("routing.yaml").get("concurrency_cap", {}) or {}
                    self.gate.refresh_cap(watcher.get("routing.yaml"))
                    manual_slot = None
                    if cap_cfg_m.get("enabled", False):
                        manual_slot = self.gate.try_acquire_provider(provider_id, providers_config)
                        if manual_slot is None:
                            logger.info(
                                f"[cap] 手动模型 {user_model} 所属 {provider_id} 并发已满，转自动路由溢出")
                    if manual_slot is not None or not cap_cfg_m.get("enabled", False):
                        logger.info(f"手动路由: {user_model} (provider: {provider_id})")
                        try:
                            async with self.gate.gate(provider_id, est, providers_config):
                                success, status_code, result = await self._forward_once(
                                    request, target, provider_conf, stream, writer)
                        finally:
                            if manual_slot is not None:
                                await manual_slot.release()
                        if success:
                            return
                        logger.warning(f"手动模型 {user_model} 失败({status_code})，回退到自动路由")

        # 自动路由(上下文感知: 大请求自动路由到大 ctx 模型)
        if est > 200000:
            logger.info(f"大上下文请求: 估算 ~{est} tokens, 启用上下文感知路由")
        chain = build_fallback_chain(task_type, est)
        if not chain:
            await self._send_error(503, "No available model", writer)
            return
        # v1.3 per-provider 并发上限：已满 provider 整体移到链尾（主模型优先+溢出）。
        # 必须在 v1.2 spread 之前——cap 决定“哪些账号还能接”，spread 只在能接的段内分散。
        cap_cfg = watcher.get("routing.yaml").get("concurrency_cap", {}) or {}
        self.gate.refresh_cap(watcher.get("routing.yaml"))  # v1.3 热刷新开关
        cap_enabled = cap_cfg.get("enabled", False)
        if cap_enabled:
            pre_cap = [m["id"] for m in chain]
            chain = _apply_capacity_cap(chain, self.gate, providers_config)
            # 计算“仍有空位”段长度（cap 段），spread 只重排这一段，满员段保留在尾
            n_avail = 0
            for m in chain:
                pid = m.get("provider", "")
                if self.gate.provider_held(pid) < self.gate.provider_cap_for(pid, providers_config):
                    n_avail += 1
                else:
                    break
            if [m["id"] for m in chain] != pre_cap:
                moved = [m for m in chain[n_avail:]]
                logger.info(
                    f"[cap] 已满账号移至链尾溢出: {sorted({m.get('provider') for m in moved})} "
                    f"(可用 {n_avail}/{len(chain)} 模型)"
                )
        else:
            n_avail = len(chain)

        # v1.2 会话感知分散路由：trace-id 粘性起点 + least-busy（仅作用于可用段）
        spread_key = _extract_spread_key(headers, request)
        spread_cfg = watcher.get("routing.yaml").get("session_spread", {})
        if spread_cfg.get("enabled", False) and spread_key and n_avail > 0:
            avail_seg, tail_seg = chain[:n_avail], chain[n_avail:]
            before = [m["id"] for m in avail_seg]
            avail_seg = _spread_chain(avail_seg, spread_key, self.gate)
            after = [m["id"] for m in avail_seg]
            chain = avail_seg + tail_seg
            if before != after:
                logger.info(
                    f"[spread] key_hash={hashlib.md5(spread_key.encode()).hexdigest()[:8]} "
                    f"起点调整: {before[0]} → {after[0]} (可用段长 {len(avail_seg)})"
                )
        fallback_path = []
        last_error = None
        last_status = 500
        full_skipped = 0          # v1.3: 因并发上限被跳过的次数
        forwarded_attempts = 0    # v1.3: 实际发起转发的次数（区分“全满”与“转发失败”）

        for idx, model in enumerate(chain):
            provider_id = model.get("provider", "")
            provider_conf = providers_config.get("providers", {}).get(provider_id, {})
            
            if idx == 0:
                logger.info(f"任务: {task_type} → 模型: {model['id']} (provider: {provider_id})")
            else:
                logger.warning(f"Fallback #{idx}: 切换到 {model['id']} (provider: {provider_id}) [前一个失败: {last_status}]")
                fallback_path.append(model["id"])
            
            # 热更新：providers/routing 变更后刷新桶参数（无需重启）
            self.gate.refresh_providers(providers_config)

            # v1.3: per-provider 并发上限——非阻塞 try-acquire，满则溢出到链上下一个 provider。
            # 用独立 cap 计数（而非 gate 的全局 inflight），从根上杜绝选路→占坑竞态超卖。
            cap_slot = None
            if cap_enabled:
                cap_slot = self.gate.try_acquire_provider(provider_id, providers_config)
                if cap_slot is None:
                    full_skipped += 1
                    logger.info(
                        f"[cap] {provider_id} 并发已达上限，溢出到下一 provider")
                    continue
            try:
                async with self.gate.gate(provider_id, est, providers_config):
                    forwarded_attempts += 1
                    success, status_code, result = await self._forward_once(
                        request, model, provider_conf, stream, writer)
            finally:
                if cap_slot is not None:
                    await cap_slot.release()
            
            if success:
                self._mark_provider_success(provider_id)
                if fallback_path:
                    logger.info(f"Fallback 成功: 最终模型 {model['id']}, 路径: {' → '.join(fallback_path)}")
                return
            
            last_status = status_code
            last_error = result
            # v1.5 统一健康反馈
            # 502/504 若是网络层异常（DNS/连接拒绝/超时），细分为 network_link vs network_upstream
            err_text = str(result)
            if status_code == 502 and err_text.startswith("Network error:"):
                # 提取异常类名
                import re
                m = re.search(r"Network error: ([A-Za-z0-9_]+):", err_text)
                if m:
                    error_kind = classify_network_error(m.group(1))
                else:
                    error_kind = classify_error(status_code, err_text)
            else:
                error_kind = classify_error(status_code, err_text)
            if error_kind in ("exhausted", "structural_failure", "network_upstream", "network_link"):
                self._record_failure(provider_id, error_kind, err_text[:100])
            elif error_kind == "rate_limit":
                # 429 突发限流：短暂退让（v1.1 KI-02），不标记
                backoff = self.gate.burst_backoff_seconds()
                if backoff > 0:
                    logger.warning(
                        f"突发限流 + 高并发(inflight={self.gate.inflight()}, "
                        f"{self.gate.inflight_ratio():.0%}) → 退让 {backoff}s 后再 fallback"
                    )
                    await asyncio.sleep(backoff)
            # 不可重试的结构性错误：跳出 fallback 链（换 provider 也没用）
            if error_kind == "structural_failure":
                # 仅在 provider 级别真的结构性失败时 break；模型级 404 应继续试其他模型
                # 400/401/403 是账号级，break；404 model not found 是模型级，继续 fallback
                if status_code in (400, 401, 403):
                    break
        
        # v1.3: 所有 provider 都因并发上限被跳过（一次转发都没发出）→
        # 在最高优先级 provider 上有界等待；等到空位则转发，超时 → 429 + Retry-After。
        if cap_enabled and forwarded_attempts == 0 and full_skipped > 0 and chain:
            wait_s = float(cap_cfg.get("all_full_wait_seconds", 20))
            target_model = chain[0]
            tpid = target_model.get("provider", "")
            tpconf = providers_config.get("providers", {}).get(tpid, {})
            logger.warning(
                f"[cap] 所有账号并发已满，在 {tpid} 上有界等待 {wait_s}s")
            try:
                cap_slot = await self.gate.acquire_provider(
                    tpid, providers_config, timeout=wait_s)
            except asyncio.TimeoutError:
                self.error_count += 1
                logger.error(f"[cap] {tpid} 等待 {wait_s}s 仍满 → 429 Retry-After")
                await self._send_error(
                    429,
                    f"All providers at concurrency capacity; retry after {int(wait_s)}s.",
                    writer, retry_after=int(wait_s))
                return
            try:
                async with self.gate.gate(tpid, est, providers_config):
                    success, status_code, result = await self._forward_once(
                        request, target_model, tpconf, stream, writer)
            finally:
                await cap_slot.release()
            if success:
                self._mark_provider_success(tpid)
                logger.info(f"[cap] 等待空位后转发成功: {target_model['id']}")
                return
            last_status = status_code
            last_error = result
            self._mark_provider_failure(tpid, status_code)

        # 所有模型都失败 — 返回聚合诊断而非最后一个错误(避免 Gateway 误判 billing)
        self.error_count += 1
        # 413 只在"上下文确实超限"时返回(链末失败是 400/404/413 等模型拒收)。
        # 网络(502/504)、配额(402)、限流(429)故障必须如实上报,
        # 让 OpenClaw 走自己的 fallback 链 —— 否则 DNS 故障会把 341k 请求误报为"超限"。
        # 背景: 2026-10-12 09:44 事故 — 双域名 DNS 挂 → 全链 502 → 误报 413。
        if last_status in (502, 504, 402, 429, 500):
            await self._send_error(last_status, str(last_error)[:500], writer)
            return
        if est > 200000:
            await self._send_error(413, f"Request context (~{est} tokens) exceeds all available models. Tip: compact the session or switch to a large-context model (longCat/LongCat-2.0).", writer)
            return
        await self._send_error(last_status, str(last_error)[:500], writer)

    async def _forward_once(self, request, model, provider_conf, stream, writer):
        base_url = provider_conf.get("base_url", "").rstrip("/")
        api_key = get_api_key(model["provider"])

        if not api_key:
            msg = f"Cannot get API key for {model['provider']}"
            await self._send_error(500, msg, writer)
            # 必须返回三元组：否则调用方 `success, status_code, result = ...` 解包
            # None 会抛 TypeError，被外层 catch 成「请求处理失败」而无法 fallback
            return False, 500, msg

        url = f"{base_url}/chat/completions"
        # 消息格式转换: OpenClaw content 数组 → provider 期望格式
        messages = request.get("messages", [])
        normalized = []
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, list):
                text_parts = []
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        text_parts.append(item.get("text", ""))
                normalized.append({**msg, "content": "\n".join(text_parts) if text_parts else ""})
            else:
                normalized.append(msg)
        payload = {**request, "model": model["model_id"], "messages": normalized}

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            # 2026-11-12 修复: 流式请求不再用 total 总时长超时。
            # 旧逻辑 total=120 会精确砍断长回合流式输出(247k ctx → 700KB+ SSE),
            # gateway 收到半截 tool call → 报 "malformed tool call"。
            # 时间戳实证: 11:34:36→11:36:36 / 11:36:39→11:38:39 均 120.0s。
            # 改用 sock_read 空闲超时: 仅在 N 秒无数据时判死,总时长不设限。
            if stream:
                timeout = aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=120)
            else:
                timeout = aiohttp.ClientTimeout(total=300)
            if stream:
                async with self.session.post(url, headers=headers, json=payload, timeout=timeout) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"Provider API 错误 (stream): {model['id']} {response.status} {error_text[:200]}")
                        return False, response.status, error_text
                    ok, sent = await self._stream_response(response, writer, model)
                    if ok:
                        return True, 200, ""
                    # 2026-11-10 修复: 流式中断不再静默。
                    # 旧逻辑 _stream_response 吞掉异常 → _forward_once 返回 success=True →
                    # fallback 链不重试 → 用户看到半截回复(14:35/14:37 事故)。
                    # 现在: 未收到结束标志 → 报 502 让链继续 fallback。
                    return False, 502, f"Stream interrupted after {sent} bytes (no finish flag)"
            else:
                async with self.session.post(url, headers=headers, json=payload, timeout=timeout) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"Provider API 错误: {model['id']} {response.status} {error_text[:200]}")
                        return False, response.status, error_text
                    resp_body = await response.read()
                    await self._send_response(200, resp_body, writer, model)
                    return True, 200, resp_body
        except aiohttp.ClientError as e:
            logger.error(f"转发失败 (network): {model['id']} {type(e).__name__}: {e}")
            return False, 502, f"Network error: {type(e).__name__}: {str(e)[:150]}"
        except asyncio.TimeoutError:
            logger.error(f"转发超时: {model['id']}")
            return False, 504, "Timeout"

    async def _stream_response(self, response: aiohttp.ClientResponse, writer, model):
        """转发流式响应。返回 (ok, sent_bytes)。

        ok=True  — 收到 provider 的 finish 标志,正常结束
        ok=False — 连接中断/未收到 finish,调用方应报 502 让 fallback 链重试
        """
        header = (
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: text/event-stream\r\n"
            "Cache-Control: no-cache\r\n"
            "X-Model-Scheduling: " + model["id"] + "\r\n"
            "Connection: keep-alive\r\n\r\n"
        )
        writer.write(header.encode())
        await writer.drain()
        sent = len(header)
        got_finish = False
        try:
            async for line in response.content:
                if line:
                    writer.write(line)
                    await writer.drain()
                    sent += len(line)
                    # OpenAI 流结束标志: data: [DONE] 或 finish_reason 非空
                    if b"[DONE]" in line:
                        got_finish = True
                    elif b'"finish_reason"' in line and b'"finish_reason":null' not in line:
                        got_finish = True
        except Exception as e:
            logger.error(f"流式传输中断: {model['id']} after {sent} bytes: {e}")
            return False, sent
        if not got_finish:
            logger.error(f"流式传输未正常结束: {model['id']} (no finish flag, {sent} bytes)")
            return False, sent
        return True, sent

    async def _send_response(self, status: int, body: bytes, writer, model=None):
        try:
            response_data = json.loads(body)
            if model:
                response_data["model_scheduling"] = {"selected_model": model["id"], "provider": model.get("provider")}
            body = json.dumps(response_data).encode()
        except Exception:
            pass
        header = f"HTTP/1.1 {status} OK\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
        writer.write(header.encode() + body)
        await writer.drain()

    async def _handle_models(self, writer):
        models_config = watcher.get("models.yaml")
        models = [{"id": m["id"], "object": "model", "owned_by": m.get("provider", "unknown")}
                  for m in models_config.get("models", []) if m.get("status") == "active"]
        body = json.dumps({"data": models, "object": "list"}).encode()
        header = f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
        writer.write(header.encode() + body)
        await writer.drain()

    async def _handle_health(self, writer):
        body = json.dumps({"status": "ok", "requests": self.request_count, "errors": self.error_count}).encode()
        header = f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
        writer.write(header.encode() + body)
        await writer.drain()

    async def _send_error(self, status: int, message: str, writer, retry_after: int | None = None):
        body = json.dumps({"error": {"message": message, "type": "proxy_error"}}).encode()
        extra = f"Retry-After: {retry_after}\r\n" if retry_after else ""
        header = f"HTTP/1.1 {status} Error\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n{extra}Connection: close\r\n\r\n"
        writer.write(header.encode() + body)
        await writer.drain()


async def startup_probe():
    """启动时探活 — 并发检测所有 provider 的 DNS + TCP + /models 端点。
    结果写入 usage.json，标记 healthy / degraded / unreachable。
    全部不可用则标记 degraded（带病上线，路由层会跳过）。
    """
    import socket
    from datetime import datetime, timezone

    logger.info("启动探活: 检测所有 provider 健康状态...")
    providers_config = watcher.get("providers.yaml")
    providers = providers_config.get("providers", {})
    if not providers:
        logger.warning("无 provider 配置，跳过探活")
        return

    # 加载现有 usage.json
    usage_path = Path(__file__).parent.parent / "config" / "usage.json"
    if usage_path.exists():
        usage = json.loads(usage_path.read_text())
    else:
        usage = {}
    usage.setdefault("providers", {})

    async def probe_one(provider_id: str, pconf: dict):
        base_url = pconf.get("base_url", "")
        if not base_url:
            return provider_id, "unreachable", "无 base_url"
        from urllib.parse import urlparse
        parsed = urlparse(base_url)
        host = parsed.hostname or ""
        port = parsed.port or (443 if parsed.scheme == "https" else 80)

        # 1. DNS 解析
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: socket.getaddrinfo(host, port))
        except socket.gaierror as e:
            return provider_id, "unreachable", f"DNS 解析失败: {e}"
        except Exception as e:
            return provider_id, "unreachable", f"DNS 异常: {e}"

        # 2. TCP 连接
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port), timeout=5.0
            )
            writer.close()
            await writer.wait_closed()
        except asyncio.TimeoutError:
            return provider_id, "unreachable", "TCP 连接超时"
        except ConnectionRefusedError:
            return provider_id, "unreachable", "TCP 连接拒绝"
        except Exception as e:
            return provider_id, "unreachable", f"TCP 异常: {e}"

        # 3. 最小 chat 请求（配额判断: /models 200 不代表配额可用）
        # 背景: 2026-10-12 — startup_probe 用 /models 探活,把 402 配额耗尽的
        #       provider 误标 healthy;真实请求 402 又标回 exhausted,状态反复横跳。
        api_key = get_api_key(provider_id)
        if not api_key:
            return provider_id, "degraded", "API key 未配置（TCP 可达但无法认证）"
        # 找该 provider 一个可用的探测模型（providers.yaml probe_model 优先）
        probe_model = pconf.get("probe_model", "")
        if not probe_model:
            try:
                models_config = watcher.get("models.yaml")
                for m in models_config.get("models", []):
                    if m.get("provider", "").lower() == provider_id.lower() and m.get("status") == "active":
                        probe_model = m.get("model_id", m.get("id", ""))
                        break
            except Exception:
                pass
        if not probe_model:
            return provider_id, "degraded", "无探测模型"
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            payload = json.dumps({
                "model": probe_model,
                "messages": [{"role": "user", "content": "hi"}],
                "max_tokens": 1,
            }).encode()
            async with aiohttp.ClientSession(timeout=timeout) as session:
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                async with session.post(f"{base_url}/chat/completions", headers=headers, data=payload) as resp:
                    if resp.status == 200:
                        return provider_id, "healthy", f"healthy ({resp.status})"
                    elif resp.status == 402:
                        return provider_id, "exhausted", "402 余额不足（配额探测）"
                    elif resp.status in (401, 403):
                        return provider_id, "degraded", f"认证失败 ({resp.status})"
                    elif resp.status == 429:
                        # 2026-11-10 修复: 探活 429 也需区分配额耗尽 vs 突发限流。
                        # 旧逻辑一律标 degraded → cp1 因瞬时突发限流被降级,排到链尾。
                        error_text = await resp.text()
                        if classify_429(error_text) == "quota":
                            return provider_id, "exhausted", "429 配额耗尽（配额探测）"
                        return provider_id, "degraded", f"限流 ({resp.status})"
                    else:
                        return provider_id, "degraded", f"HTTP {resp.status}"
        except asyncio.TimeoutError:
            return provider_id, "degraded", "chat 探测超时（TCP 可达）"
        except aiohttp.ClientError as e:
            return provider_id, "degraded", f"chat 探测错误: {type(e).__name__}"
        except Exception as e:
            return provider_id, "degraded", f"chat 探测异常: {e}"

    # 并发探活
    tasks = [probe_one(pid, pconf) for pid, pconf in providers.items()]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    now = datetime.now(timezone.utc).isoformat()
    healthy_count = 0
    for result in results:
        if isinstance(result, Exception):
            logger.error(f"探活异常: {result}")
            continue
        pid, status, detail = result
        usage["providers"].setdefault(pid, {})
        prev_health = usage["providers"].get(pid, {}).get("health", {})
        # 2026-11-08 修复(根因2): 探活不得无条件覆盖 last_checked。
        # 旧逻辑每次探活都写 now → 每次 proxy 重启都把 exhausted 的 TTL 时钟归零,
        # 导致 1h 自愈永远到不了。现在仅在【状态变化】或【首次标记】时刷新时间戳,
        # 状态不变则保留原 last_checked,让 TTL 正常衰减。
        prev_status = prev_health.get("status", "")
        if status != prev_status or not prev_health.get("last_checked"):
            usage["providers"][pid]["health"] = {
                "status": status,
                "last_checked": now,
                "detail": detail,
            }
        else:
            usage["providers"][pid]["health"] = {
                "status": status,
                "last_checked": prev_health.get("last_checked"),
                "detail": detail or prev_health.get("detail", ""),
            }
        if status == "healthy":
            healthy_count += 1
        logger.info(f"  {pid}: {status} — {detail}")

    usage_path.write_text(json.dumps(usage, indent=2, ensure_ascii=False))
    total = len(results)
    logger.info(f"探活完成: {healthy_count}/{total} healthy")
    if healthy_count == 0:
        logger.critical("⚠️ 所有 provider 不可用！proxy 将以 degraded 模式启动")


async def periodic_probe_loop(handler: ProxyHandler):
    """v1.5 周期性探活：只探测【非 healthy】的 provider，避免活 provider 被过期误标饿死。

    - 周期 = auto_quarantine.probe_interval_seconds（默认 900s = 15min）
    - 用最小 chat 请求（max_tokens=probe_max_tokens）而非 /models（避免 402 误判）
    - 成功 → healthy + 清零 escalation；失败 → 保持原状态（不恶化，由运行时反馈负责）
    """
    import time as _t
    await asyncio.sleep(60)  # 启动后先等 1min，让启动探活 + 流量稳定
    while True:
        try:
            cfg = handler._cfg()
            if not cfg["_enabled"]:
                await asyncio.sleep(60)
                continue
            interval = cfg.get("probe_interval_seconds", 900)
            await _probe_unhealthy_providers(handler, cfg)
            await asyncio.sleep(interval)
        except asyncio.CancelledError:
            logger.info("周期性探活任务已取消")
            return
        except Exception as e:
            logger.error(f"周期性探活异常: {e}")
            await asyncio.sleep(60)


async def _probe_unhealthy_providers(handler: ProxyHandler, cfg: dict):
    """遍历所有非 healthy 且 enabled 的 provider，挨个发最小 chat 请求。"""
    providers_config = watcher.get("providers.yaml") if hasattr(watcher, "get") else {}
    usage_data = watcher.get("usage.json") if hasattr(watcher, "get") else {}
    providers = providers_config.get("providers", {})
    usage_providers = usage_data.get("providers", {})
    models_config = watcher.get("models.yaml") if hasattr(watcher, "get") else {}

    # 为每个 provider 找一个可用 model（用于最小 chat 探测）
    def _pick_model(pid: str) -> str | None:
        for m in models_config.get("models", []):
            if m.get("provider", "").lower() == pid.lower() and m.get("status") == "active":
                return m.get("model_id") or m.get("id")
        return None

    restored = 0
    probed = 0
    for pid, pconf in providers.items():
        if not pconf.get("enabled", False):
            continue
        h = usage_providers.get(pid, {}).get("health", {})
        status = h.get("status", "healthy")
        if status == "healthy":
            continue  # 只探非 healthy 的
        # 排除仍在冷却期内的（没必要探）
        cooldown = int(h.get("cooldown", HEALTH_TTL_SECONDS))
        age = _health_age_seconds(h.get("last_checked", ""))
        if age is not None and age < cooldown and status in ("exhausted", "unreachable"):
            continue

        model_id = _pick_model(pid)
        if not model_id:
            continue

        probed += 1
        ok = await _probe_provider_chat(pid, model_id, cfg.get("probe_max_tokens", 5))
        if ok:
            _write_provider_health(pid, "healthy",
                                   f"主动探活成功（{model_id}），自动恢复",
                                   cooldown=cooldown, escalation_level=0,
                                   strip_manual=False)
            restored += 1
            handler._reset_streak(pid)

    if probed > 0:
        logger.info(f"周期性探活: 探测 {probed} 个非 healthy provider，恢复 {restored} 个")


async def _probe_provider_chat(provider_id: str, model_id: str, max_tokens: int = 5) -> bool:
    """对指定 provider 发一个最小 chat 请求，成功返回 True。

    失败静默返回 False，不影响主流程。
    """
    import aiohttp as _aio
    base_url = ""
    api_key = get_api_key(provider_id)
    if not api_key:
        return False
    providers_config = watcher.get("providers.yaml") if hasattr(watcher, "get") else {}
    for pid, c in providers_config.get("providers", {}).items():
        if pid.lower() == provider_id.lower():
            base_url = c.get("base_url", "")
            break
    if not base_url:
        return False
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": max_tokens,
    }
    try:
        timeout = _aio.ClientTimeout(total=30)
        async with _aio.ClientSession() as s:
            async with s.post(url, headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }, json=payload, timeout=timeout) as r:
                return r.status == 200
    except Exception:
        return False


async def main():
    parser = argparse.ArgumentParser(description="model-scheduling 代理服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--skip-probe", action="store_true", help="跳过启动探活")
    args = parser.parse_args()

    watcher.start()

    # 启动探活（除非显式跳过）
    if not args.skip_probe:
        await startup_probe()

    handler = ProxyHandler()

    server = await asyncio.start_server(
        handler.handle_request, 
        args.host, 
        args.port
    )
    addr = server.sockets[0].getsockname()
    logger.info(f"代理服务已启动: {addr[0]}:{addr[1]}")
    print(f"✅ 代理服务已启动: {addr[0]}:{addr[1]}")

    # v1.5：周期性探活（后台 task，解决"活 provider 被过期误标饿死"）
    probe_task = asyncio.create_task(
        periodic_probe_loop(handler),
        name="periodic-health-probe"
    )

    async with server:
        await server.serve_forever()
    probe_task.cancel()
    try:
        await probe_task
    except asyncio.CancelledError:
        pass


if __name__ == "__main__":
    asyncio.run(main())
