"""finance_engine 跨平台兼容包（W3 适配，2027-01-01）

背景：`L3-business/components/finance_engine` 是被 git 跟踪的 symlink
（→ finance-engine），用于兼容 `from finance_engine import *`（registry
测试命令 + 包内绝对导入依赖它）。Windows 检出（core.symlinks=false）时
symlink 断链 → 导入失败。

适配：本目录是**真实目录**（非 symlink），作为 `finance_engine` 包名在
symlink 断链时的兜底解析路径。本包把 finance-engine 组件根加入 sys.path，
并以 `core.*` 顶层子模块 re-export 同名接口，因此 `from finance_engine
import *` 在 symlink 存在或缺失时均可解析。

不删除 symlink：registry 测试命令与历史引用仍依赖它；本包仅作跨平台兜底。
"""

import sys
import os

# 将 finance-engine 组件根加入 sys.path（core/ fin001_account/ 等为顶层子模块）
_COMPONENT_ROOT = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..")
)
if _COMPONENT_ROOT not in sys.path:
    sys.path.insert(0, _COMPONENT_ROOT)

# 顶层 re-export：`from finance_engine import *` 可用（与 symlink 等价）
from core.db.repositories import (  # noqa: F401
    BaseRepository,
    FamilyRepository,
    AccountRepository,
    TransactionRepository,
    CategoryRepository,
)

__version__ = "0.1.0"
__layer__ = "L3"
