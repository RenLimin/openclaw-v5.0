# VERIFICATION：OA 757 备注自动托管 canvas v1.0

> 日期：2026-12-02 ｜ 对应设计：DESIGN-DETAIL-oa-remark-canvas-v1.0.md

## 验收结果

| # | 验收项 | 结果 | 证据 |
|---|---|---|---|
| 1 | remark Markdown 子集→HTML（结论横幅/有序列表/引用块/加粗/缩进续行） | ✅ | test_render_html_subset |
| 2 | 稳定 doc id + bundle 写出 + 幂等覆盖 | ✅ | test_doc_id_stable / test_stage_writes_bundle_and_idempotent（cv_oa_757_890495，manifest kind=html_bundle/surface/retentionScope 正确） |
| 3 | canvas 根不存在 → staged=false 不抛异常 | ✅ | test_root_missing_returns_not_staged（canvas_root_missing） |
| 4 | HTML 注入转义（`<script>`/onerror） | ✅ | test_html_escaped_against_injection（&lt;script&gt;，无裸尖括号） |
| 5 | 不触网/不写真实 home | ✅ | 全部用 tmp_path 注入 root |
| 6 | 全量回归 | ✅ | 419 passed, 8 skipped |
| 7 | 真实编排 890495 自动托管 | ✅ | approval-summary.json results[].canvas.staged=true，id=cv_oa_757_890495，index.html+manifest.json 落盘 |
| 8 | 主链不被托管失败阻断 | ✅ | stage 全程 try/except → canvas.staged=false+reason；best-effort |
| 9 | webchat 可看 | ✅ | [embed ref="cv_oa_757_890495"] 渲染（退回补充横幅） |

## 回归命令
```
python3 -m pytest tests/unit/test_canvas_staging.py -q   # 5 passed
python3 -m pytest tests/unit/ -q                          # 419 passed, 8 skipped
python3 cli/contractctl.py oa-approval --requestid 890495 # canvas.staged=true
```

## 边界
- canvas 根解析：`OPENCLAW_CANVAS_DOCS` > `~/.openclaw/canvas/documents`；sandbox 无此目录自动跳过。
- 磁盘 `remark-<rid>.md` 仍是权威归档产物；canvas 是 webchat 渲染副本（retentionScope=session）。
