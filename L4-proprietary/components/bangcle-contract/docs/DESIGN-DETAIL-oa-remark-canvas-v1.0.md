# DESIGN：OA 757 审批备注自动托管 canvas（webchat 可看）v1.0

> 日期：2026-12-02 ｜ 触发：Rex 反馈 remark-890495.md 在 webchat「打开本地路径」404。

## 1. 问题
- 编排产物 `data/reports/remark-<rid>.md` 是主机绝对路径，webchat 的「打开本地路径」
  不映射主机磁盘（托管根是 canvas），点击报
  `ERR_FILE_NOT_FOUND file:///Users/.../remark-890495.md`。
- 2026-12-01 的 889410/889560 手工建过 canvas 文档 `cv_oa_757_approval_20261201` 才能看；
  890495 漏了这步 → 能力不一致、靠人记。

## 2. 目标 / 非目标
- 目标：编排写出 remark 后**自动** stage 一份 canvas html_bundle，webchat 直接 `[embed ref]` 可看。
- 非目标：不替代磁盘 .md 原件（原件仍为权威可归档产物）；不做 OA 写操作；不外发合同原文。

## 3. 方案
- 新增 `services/oa/enhance/canvas_staging.py`（纯函数、无网络）：
  - `remark_to_html(md) -> str`：只渲染 remark 实际使用的 Markdown 子集
    （【审批建议】横幅、有序列表、`> ` 溯源块、`---`、`**bold**`、缩进续行），
    全部 HTML 转义，防注入。
  - `stage_remark_canvas(...) -> dict|None`：写 `cv_oa_757_<rid>/index.html`+`manifest.json`。
    - doc id 稳定（`cv_oa_757_<rid>`），同日/重跑幂等覆盖，embed ref 不变。
    - canvas 根解析：环境变量 `OPENCLAW_CANVAS_DOCS` > `~/.openclaw/canvas/documents`；
      根不存在/不可写 → 返回 None（sandbox 无此目录时静默跳过）。
- orchestrator 在写出 `remark-<rid>.md` 后 best-effort 调用；**任何异常不阻断审批主链**，
  结果写入 `ApprovalResult.canvas`（id/title/entryUrl/staged=false+reason）。
- manifest 对齐既有 bundle 字段（kind=html_bundle / surface=assistant_message /
  retentionScope=session / cspSandbox=scripts）。

## 4. 验收标准
1. 单测（tmp_path，不触网不写真实 home）：890495 风格 remark → 生成 index.html+manifest，
   结论横幅含「退回补充」、列表/溯源块/加粗正确渲染、HTML 转义生效、id 稳定幂等。
2. canvas 根不存在 → 返回 None 且不抛异常。
3. 注入用例：remark 含 `<script>` 时被转义。
4. 全量回归通过；真实编排 890495 重跑后 `ApprovalResult.canvas.staged=true`。
