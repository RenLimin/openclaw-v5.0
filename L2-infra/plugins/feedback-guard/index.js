import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import { createRequire } from "node:module";

const requireShim = createRequire(import.meta.url);

/**
 * feedback-guard v1.0 —— Agent 回复反馈规范守护（RUN-RULES v2.1 §一·b 落地）
 *
 * 机器门禁定位（对应缺口 1「输出门禁」）：
 *   文档规则管「怎么写」，本插件在 reply_payload_sending（normalize 后、渠道投递前）
 *   对最终回复做**轻量结构校验**，违规追加提醒（mode=notify，默认）或取消发送（mode=block）。
 *
 * 校验项（与 RUN-RULES v2.1 对齐）：
 *   1. L0 体量：≤3 行正文 + 单行压缩签名（B0.1，治"自保式冗长"）
 *   2. L1/L2 签名完整性：完整三行块含 model/ctx/fallback（B2 模型信息签名）
 *   3. 结论先行：长回复（>12 行）首段必须含结论信号（B5 交付汇报 BLUF）
 *   4. 失败 5 要素：失败语境下必须含 现象/根因/已尝试/拍板点/状态（B4）
 *
 * 设计约束（对齐架构）：
 *   - 只读校验 + 尾部追加提醒，**永不改动回复正文**（方案 A：规则库单一权威，插件只提醒）
 *   - 签名缺失只记录不阻断（mode=notify 默认）；block 模式才 cancel
 *   - usageState 提供真实后台 model（resolvedRef），无需额外探测
 *   - 日志 JSONL 落盘（默认 workspace/.feedback-guard/violations.jsonl，可配）
 */

const VIOLATION_LOG_DEFAULT = ".feedback-guard/violations.jsonl";

// ── 校验逻辑（纯函数，便于测试） ──

/** 判定回复体量级别：正文≤3行+单行签名为L0；≤12行 L1；否则 L2 */
export function classifyLevel(text = "") {
  const body = stripSignature(text);
  const lineCount = body.split("\n").filter((l) => l.trim().length > 0).length;
  if (lineCount <= 3) return "L0";
  if (lineCount <= 12) return "L1";
  return "L2";
}

// 完整 L1/L2 签名块：RUN-RULES v2.1 §B2 权威格式为开头单分隔线（无闭合 ---）；
// SOUL.md 旧模板为首尾双分隔线。两种都接受。
// model 行含 | 且带 ctx/fallback 字段。
const FULL_SIG_RE = /(?:^|\n)---\s*\n🦞 model:[^\n]*\|[^\n]*(?:ctx|context|fallback)[^\n]*\n?(?:---\s*)?(?=\n|$)/gi;

/** 去掉签名块（完整块或 L0 单行尾注），返回正文 */
export function stripSignature(text = "") {
  let t = text;
  // 完整签名块（单/双分隔线两种形态）
  t = t.replace(FULL_SIG_RE, "");
  // 残余单行签名（L0 压缩签名）
  t = t.replace(/(?:^|\n)🦞 model:[^\n]*/g, "");
  return t.trim();
}

/** 是否含完整 L1/L2 签名块（model 行含 | 且带 ctx/fallback；单/双分隔线均可） */
export function hasFullSignature(text = "") {
  return new RegExp(FULL_SIG_RE.source, "i").test(text);
}

/** 是否含 L0 单行压缩签名（本机路由 + 后台实际双信息；须先排除完整块） */
export function hasL0Signature(text = "") {
  // 先剥掉完整块，避免把块内 model 行误判为 L0 单行签名
  const withoutBlock = text.replace(FULL_SIG_RE, "");
  const m = withoutBlock.match(/🦞 model:\s*([^\n]+)/);
  if (!m) return false;
  const line = m[1];
  // L0 压缩签名特征：明确的双信息标记（实际/→/=>），且不是含 ctx/fallback 的完整块行
  if (/(ctx|context|fallback)/i.test(line)) return false;
  return /(实际|→|=>)/.test(line);
}

/** 结论先行：正文首非空行须含结论信号词 */
export function hasConclusionFirst(text = "") {
  const body = stripSignature(text);
  const firstLine = body.split("\n").find((l) => l.trim().length > 0);
  if (!firstLine) return false;
  return /(✅|❌|完成|失败|成功|结论|结果|达成|未达成|阻塞|blocked|done|fail|✓|✗|🔴|🟢|无法)/i.test(firstLine);
}

/** 失败 5 要素：失败语境下检查 现象/根因/已尝试/拍板/状态；非失败语境返回 null */
export function checkFailureFive(text = "") {
  if (!/(失败|报错|错误|阻塞|failed|error|blocked|无法|超时|拒绝)/i.test(text)) return null;
  const markers = [
    { key: "现象", re: /(现象|实际发生|报错|错误信息|命令|输出)/i },
    { key: "根因", re: /(根因|原因|cause|root cause)/i },
    { key: "已尝试", re: /(已尝试|尝试过|已试|tried|attempted)/i },
    { key: "拍板", re: /(拍板|请你|需要你|请 Rex|等你|决策|选项|怎么办)/i },
    { key: "状态", re: /(状态|在途|脏工作树|进程|当前系统|残留)/i },
  ];
  const missing = markers.filter((m) => !m.re.test(text)).map((m) => m.key);
  return missing.length === 0 ? null : missing;
}

/** 主校验入口：返回违规数组 [{rule, level, detail}] */
export function validateReply(text = "", opts = {}) {
  const violations = [];
  const lvl = opts.levelOverride || classifyLevel(text);

  // 签名检查
  if (lvl === "L0") {
    if (!hasL0Signature(text)) {
      violations.push({ rule: "signature", level: "L0", detail: "L0 需单行压缩签名（本机路由 + 后台实际双信息）" });
    }
  } else if (!hasFullSignature(text)) {
    violations.push({ rule: "signature", level: lvl, detail: "L1/L2 需完整三行签名块（model/ctx/fallback）" });
  }

  // L0 体量检查（治自保式冗长）：用了 L0 压缩签名但正文超 3 行 = 误标 L0
  const body = stripSignature(text);
  const lineCount = body.split("\n").filter((l) => l.trim().length > 0).length;
  if (hasL0Signature(text) && lineCount > 3) {
    violations.push({ rule: "l0Length", level: "L0", detail: `L0 正文应 ≤3 行，当前 ${lineCount} 行` });
  }

  // 结论先行（仅长回复 >12 行）
  if (lvl !== "L0" && text.split("\n").filter((l) => l.trim()).length > 12) {
    if (!hasConclusionFirst(text)) {
      violations.push({ rule: "conclusionFirst", level: lvl, detail: "长回复需结论先行（BLUF：首段给结果）" });
    }
  }

  // 失败 5 要素
  const five = checkFailureFive(text);
  if (five) {
    violations.push({ rule: "failureFive", level: lvl, detail: `失败反馈缺 ${five.join("/")}（B4 五要素）` });
  }

  // 规则开关过滤（rules[rule] !== false 才检查）
  const rulesOn = opts.rules || {};
  return violations.filter((v) => rulesOn[v.rule] !== false);
}

/** 追加提醒尾部（不改动正文） */
export function buildReminder(violations, mode) {
  const items = violations.map((v) => `- ${v.rule}: ${v.detail}`).join("\n");
  const head = mode === "block" ? "🚫" : "⚠️";
  return `\n\n${head} [feedback-guard] 反馈规范提示（RUN-RULES v2.1 §一·b）：\n${items}\n（L0 允许压缩单行签名；L1/L2 需完整三行块）`;
}

// ── 插件入口 ──

export default definePluginEntry({
  id: "feedback-guard",
  name: "Feedback Guard",
  description: "Agent 回复反馈规范守护（RUN-RULES v2.1 §一·b 落地）：签名校验 / L0 体量 / 结论先行 / 失败 5 要素",
  configSchema: {
    type: "object",
    additionalProperties: false,
    properties: {
      mode: {
        type: "string",
        enum: ["notify", "block"],
        default: "notify",
        description: "notify=仅追加提醒（默认）；block=违规取消发送（慎用）",
      },
      rules: {
        type: "object",
        properties: {
          signature: { type: "boolean", description: "模型签名检查" },
          l0Length: { type: "boolean", description: "L0 体量检查" },
          conclusionFirst: { type: "boolean", description: "长回复结论先行检查" },
          failureFive: { type: "boolean", description: "失败反馈 5 要素检查" },
        },
      },
      logFile: {
        type: "string",
        description: "违规记录 JSONL 路径（绝对路径或 workspace 相对）",
      },
    },
  },
  register(api) {
    const pluginConfig = api.pluginConfig || {};
    const cfg = {
      mode: pluginConfig.mode ?? "notify",
      rules: pluginConfig.rules || {},
      logFile: pluginConfig.logFile || VIOLATION_LOG_DEFAULT,
    };
    const logger = api.logger;

    /** 违规落盘（JSONL append） */
    function logViolation(entry) {
      try {
        const fs = requireShim("node:fs");
        const path = requireShim("node:path");
        const base = api.rootDir || process.cwd();
        const full = path.isAbsolute(cfg.logFile) ? cfg.logFile : path.join(base, cfg.logFile);
        fs.mkdirSync(path.dirname(full), { recursive: true });
        fs.appendFileSync(full, JSON.stringify(entry) + "\n");
      } catch (err) {
        logger.warn(`[FeedbackGuard] log write failed: ${err?.message || err}`);
      }
    }

    api.on(
      "reply_payload_sending",
      (event, ctx) => {
        const payload = event?.payload;
        if (!payload) return;
        const text = payload.text || payload.fallbackText?.text || "";
        if (!text || text.trim().length === 0) return; // 纯媒体/无声回复跳过

        // 排除非正文 payload（reasoning/commentary/进度草稿等）
        if (payload.isReasoning || payload.isCommentary) return;

        const violations = validateReply(text, { rules: cfg.rules });
        if (violations.length === 0) return;

        // 记录（含后台真实模型，来自 usageState）
        logViolation({
          ts: new Date().toISOString(),
          sessionKey: ctx?.sessionKey || event?.sessionKey || "",
          rule: violations.map((v) => v.rule).join(","),
          level: violations[0]?.level || "?",
          mode: cfg.mode,
          resolvedModel: event?.usageState?.resolvedRef || event?.usageState?.model || "",
          requestedModel: event?.usageState?.requested || "",
        });

        if (cfg.mode === "block") {
          logger.warn(`[FeedbackGuard] BLOCK reply (${violations.map((v) => v.rule).join(",")})`);
          return {
            cancel: true,
            reason: `feedback-guard: ${violations.map((v) => v.rule).join(",")}`,
          };
        }

        // notify：尾部追加提醒
        logger.info(`[FeedbackGuard] notify (${violations.map((v) => v.rule).join(",")}) session=${ctx?.sessionKey || ""}`);
        const reminder = buildReminder(violations, cfg.mode);
        return { payload: { ...payload, text: text + reminder } };
      },
      { priority: 50 },
    );
  },
});
