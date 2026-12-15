import { test } from "node:test";
import assert from "node:assert/strict";
import {
  classifyLevel,
  stripSignature,
  hasFullSignature,
  hasL0Signature,
  hasConclusionFirst,
  checkFailureFive,
  validateReply,
  buildReminder,
} from "../index.js";

// ── classifyLevel ──

test("classifyLevel: L0 轻量（≤3 行正文）", () => {
  assert.equal(classifyLevel("完成。路径：tmp/x.md"), "L0");
});

test("classifyLevel: L1 标准（4-12 行）", () => {
  const text = "结论\n\n证据 1\n证据 2\n\n遗留 A\n遗留 B\n\n---\n🦞 model: a/b | ctx: 1 | fallback: c";
  assert.equal(classifyLevel(text), "L1");
});

test("classifyLevel: L2 重型（>12 行）", () => {
  const lines = Array.from({ length: 15 }, (_, i) => `line ${i}`);
  assert.equal(classifyLevel(lines.join("\n")), "L2");
});

// ── stripSignature ──

test("stripSignature: 去掉权威格式（单分隔线、无闭合）", () => {
  const text = "正文\n\n---\n🦞 model: a/b | ctx: 1 | fallback: c";
  assert.equal(stripSignature(text), "正文");
});

test("stripSignature: 去掉三行块", () => {
  const text = "正文\n\n---\n🦞 model: a/b | ctx: 1 | fallback: c\n---";
  assert.equal(stripSignature(text), "正文");
});

test("stripSignature: 去掉 L0 单行尾注", () => {
  const text = "完成。\n🦞 model: model-scheduling/auto · 实际: deepseek-v4-flash";
  assert.equal(stripSignature(text), "完成。");
});

// ── hasFullSignature ──

test("hasFullSignature: 完整三行块通过", () => {
  const text = "结论\n\n---\n🦞 model: a/b | ctx: 229k | fallback: c\n---";
  assert.equal(hasFullSignature(text), true);
});

test("hasFullSignature: 权威格式（开头单分隔线、无闭合）通过", () => {
  const text = "结论\n\n---\n🦞 model: a/b | ctx: 229k | fallback: c";
  assert.equal(hasFullSignature(text), true);
});

test("hasFullSignature: 缺 ctx/fallback 不通过", () => {
  const text = "结论\n\n---\n🦞 model: a/b\n---";
  assert.equal(hasFullSignature(text), false);
});

test("hasFullSignature: 无签名不通过", () => {
  assert.equal(hasFullSignature("普通回复"), false);
});

// ── hasL0Signature ──

test("hasL0Signature: 单行双信息签名通过", () => {
  const text = "完成。\n🦞 model: model-scheduling/auto · 实际: deepseek-v4-flash";
  assert.equal(hasL0Signature(text), true);
});

test("hasL0Signature: 单行但无双信息不通过", () => {
  const text = "完成。\n🦞 model: some-model";
  assert.equal(hasL0Signature(text), false);
});

test("hasL0Signature: 无签名不通过", () => {
  assert.equal(hasL0Signature("完成。"), false);
});

// ── hasConclusionFirst ──

test("hasConclusionFirst: 结论词开头通过", () => {
  assert.equal(hasConclusionFirst("✅ 完成：G6 端到端验证通过。\n\n详细…"), true);
});

test("hasConclusionFirst: 无结论词不通过", () => {
  assert.equal(hasConclusionFirst("首先我们来看背景…\n然后…"), false);
});

// ── checkFailureFive ──

test("checkFailureFive: 失败语境缺要素返回缺失列表", () => {
  const text = "刚才失败了，报错了。";
  const missing = checkFailureFive(text);
  assert.ok(Array.isArray(missing));
  assert.ok(missing.length >= 3);
});

test("checkFailureFive: 五要素齐全返回 null", () => {
  const text = [
    "任务失败。",
    "现象：exec 报错 xxx",
    "根因：路径不存在",
    "已尝试：重试 2 次",
    "需要你拍板：换方案 A 还是 B",
    "当前状态：无在途进程，工作树干净",
  ].join("\n");
  assert.equal(checkFailureFive(text), null);
});

test("checkFailureFive: 非失败语境返回 null", () => {
  assert.equal(checkFailureFive("任务完成，一切正常。"), null);
});

// ── validateReply ──

test("validateReply: 合规 L0 无违规", () => {
  const text = "完成。路径：tmp/x.md\n🦞 model: model-scheduling/auto · 实际: deepseek-v4-flash";
  assert.deepEqual(validateReply(text), []);
});

test("validateReply: 合规 L1 无违规", () => {
  const text = [
    "## 结论",
    "完成。",
    "",
    "## 证据",
    "测试通过",
    "",
    "## 遗留",
    "无",
    "",
    "---",
    "🦞 model: a/b | ctx: 229k | fallback: c",
    "---",
  ].join("\n");
  assert.deepEqual(validateReply(text), []);
});

test("validateReply: 合规 L1 无违规（权威单分隔线格式）", () => {
  const text = [
    "## 结论",
    "完成。",
    "",
    "## 证据",
    "测试通过",
    "",
    "## 遗留",
    "无",
    "",
    "---",
    "🦞 model: a/b | ctx: 229k | fallback: c",
  ].join("\n");
  assert.deepEqual(validateReply(text), []);
});

test("validateReply: 真实主会话签名形态零误报", () => {
  const lines = ["✅ 推送完成。", "", "证据：origin/main 0/0 同步。"];
  for (let i = 0; i < 12; i++) lines.push(`正文行 ${i}`);
  lines.push("", "---", "🦞 model: model-scheduling/auto | ctx: 229k | fallback: deepseek-v4-flash");
  const v = validateReply(lines.join("\n"));
  assert.deepEqual(v, []);
});

test("validateReply: L0 缺签名报违规", () => {
  const v = validateReply("完成。路径：tmp/x.md");
  assert.ok(v.some((x) => x.rule === "signature"));
});

test("validateReply: L0 超 3 行报 l0Length", () => {
  const text = "行1\n行2\n行3\n行4\n🦞 model: m · 实际: b";
  const v = validateReply(text);
  assert.ok(v.some((x) => x.rule === "l0Length"));
});

test("validateReply: 长回复无结论先行报 conclusionFirst", () => {
  const lines = Array.from({ length: 15 }, (_, i) => `细节 ${i}`);
  const text = lines.join("\n") + "\n\n---\n🦞 model: a/b | ctx: 1 | fallback: c";
  const v = validateReply(text);
  assert.ok(v.some((x) => x.rule === "conclusionFirst"));
});

test("validateReply: 规则开关可关闭单项", () => {
  const text = "完成。路径：tmp/x.md"; // 缺签名
  const v = validateReply(text, { rules: { signature: false } });
  assert.deepEqual(v, []);
});

// ── buildReminder ──

test("buildReminder: 生成提醒尾部", () => {
  const reminder = buildReminder([{ rule: "signature", level: "L0", detail: "L0 需单行压缩签名" }], "notify");
  assert.match(reminder, /feedback-guard/);
  assert.match(reminder, /signature/);
  assert.match(reminder, /⚠️/);
});
