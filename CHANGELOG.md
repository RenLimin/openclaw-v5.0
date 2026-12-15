# Changelog

本仓库遵循语义化版本（SemVer 2.0 裁剪版），变更分级与版本跃迁规则见
`docs/conventions/version-management.md`。

格式遵循 Keep a Changelog 1.0.0：最新在前、ISO 日期、六分类。

## [Unreleased]

### Fixed

- 补齐系统版本变更管理**设计大纲文档**入库缺口（P0）：代码/规范已落地 8 个提交，
  但 `DESIGN-OUTLINE-*` 设计文档一直未跟踪（设计先行铁律的闭环缺口）。
  现以 v1.1 定稿入库（文件名 v1.0→v1.1，符合三源一致），更新状态为已落地、
  §9 验收 17/17 勾选、锁模型同步为 token 凭证、修正两处引用指针。
- 资产 version 字段历史欠账回填（P1）：98/99 资产此前无 version，
  统一以 v1.0.0 作为 SemVer 追踪基线纳入版本管理（registry 为唯一权威源，
  inventory 不重复登记 version）；config 保持 v1.1.1。
- 共享文件锁所有权模型修正（v1.1.1）：exec 环境无会话标识注入，原「按会话名鉴权」是假安全。
  改为一次性随机 lockToken 凭证；check（门禁）只验存在+TTL+CAS，不验持有者。
  新增 status 子命令 + 规范 §3.4 机制边界说明。安全底线明确为 CAS 而非锁。

### Added

- 系统级版本与变更管理规范 v1.0 落地完成：
  - 版本三源一致门禁（`version_consistency_check.py`，asset_gate 步骤 11）
  - 变更管理门禁（`change_management_check.py` 四同步+变更史，asset_gate 步骤 12；
    safe_commit BREAKING↔MAJOR 匹配）
  - 共享文件编辑租约锁 + CAS（`shared-files.yaml` S/A/B 三层清单 + `shared_file_lock.py`，
    safe_commit preflight + asset_gate 步骤 13）
  - `config` 资产入册 v1.1.0（新增 version/interfaces/entry）

## [v1.0.0] - 2026-12-15

### Added

- 首版 Changelog：以本文件为系统级变更视图的起点。
- 语义化版本裁剪规则：新资产从 v1.0.0 起步；PATCH 不进文件名（防断引用链）。
- 资产变更四同步从建议升级为强制门禁（registry / inventory / 知识库索引 / 测试）。
