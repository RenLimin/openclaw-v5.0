# Changelog

本仓库遵循语义化版本（SemVer 2.0 裁剪版），变更分级与版本跃迁规则见
`docs/conventions/version-management.md`。

格式遵循 Keep a Changelog 1.0.0：最新在前、ISO 日期、六分类。

## [Unreleased]

### Added

- 系统级版本与变更管理规范 v1.0（`docs/conventions/version-management.md`），
  统一散落于 BUILD-RULES §5.4/§8、commit-and-config、multi-session-build §六 的版本/变更口径；
  版本号唯一权威源 = capability-registry `version` 字段，文件名/文档内/registry 三源一致强制；
  变更分级 L1（局部预授权）/ L2（跨资产四同步）/ L3（系统级 owner 拍板）；
  共享文件编辑租约锁 + CAS 提交门禁（S/A/B 三层清单）。

## [v1.0.0] - 2026-12-15

### Added

- 首版 Changelog：以本文件为系统级变更视图的起点。
- 语义化版本裁剪规则：新资产从 v1.0.0 起步；PATCH 不进文件名（防断引用链）。
- 资产变更四同步从建议升级为强制门禁（registry / inventory / 知识库索引 / 测试）。
