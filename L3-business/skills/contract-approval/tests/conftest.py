"""
pytest 收集配置 — contract-approval

`tests/test_l3_contract.py` 是「独立脚本」式契约测试：按 docs/VERIFICATION-v1.0.md
以 `python3 tests/test_l3_contract.py` 直跑（实测 18/18 通过），不是 pytest 用例。

它模块顶层即执行断言并在末尾 `sys.exit(0/1)`；pytest 收集该文件时会在 **import 阶段**
执行到 `sys.exit(0)`，抛 `SystemExit` → `INTERNALERROR`，打断该目录下任何 pytest 运行。
（`__test__ = False` 对此无效：错误发生在 import 期间，pytest 尚未读取该属性。）

故在此显式将其排除出 pytest 收集；对文档规定的直跑方式没有任何影响。
"""
collect_ignore = ["test_l3_contract.py"]
