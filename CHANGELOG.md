# Changelog

本仓库遵循语义化版本（SemVer 2.0 裁剪版），变更分级与版本跃迁规则见
`docs/conventions/version-management.md`。

格式遵循 Keep a Changelog 1.0.0：最新在前、ISO 日期、六分类。

## [Unreleased]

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
