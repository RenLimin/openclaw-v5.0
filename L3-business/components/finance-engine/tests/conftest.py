"""finance-engine 测试共享配置"""

import sys
from pathlib import Path

# 将 finance-engine 组件根加入 sys.path
# 包内模块 fin001_account/fin002_loan/... 为子包，测试直接 `from fin002_loan import ...`
# （旧版 PARENT_DIR 指向 components/，导入 fin002_loan 失败——收集 4 error）
PARENT_DIR = Path(__file__).resolve().parent.parent  # finance-engine 组件根（fin002_loan 等子包）
COMPONENTS_DIR = Path(__file__).resolve().parent.parent.parent  # components/（finance_engine 符号链接）
sys.path.insert(0, str(PARENT_DIR))
sys.path.insert(0, str(COMPONENTS_DIR))
