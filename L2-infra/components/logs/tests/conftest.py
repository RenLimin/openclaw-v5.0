# conftest for L2 component tests
# 组件根含 __init__.py（用 `from src.aggregator` 顶层导入）；pytest 收集 tests/ 时
# 会先执行组件根 __init__，此时需让 `src` 包可导入，否则 ModuleNotFoundError。
import sys
from pathlib import Path

COMPONENT = Path(__file__).resolve().parents[1]
if str(COMPONENT) not in sys.path:
    sys.path.insert(0, str(COMPONENT))

collect_ignore = ["../__init__.py"]
