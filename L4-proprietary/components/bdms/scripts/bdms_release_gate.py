#!/usr/bin/env python3
"""BDMS 发布门禁（薄封装，稳定入口，向后兼容）。

通用实现已上收到系统级引擎 L2-infra/components/config/release_gate.py；
BDMS 只保留声明式契约 ../release-gate.yaml，本脚本等价于：

    python3 L2-infra/components/config/release_gate.py --component bdms-web [--fast]

用法：
    python3 scripts/bdms_release_gate.py            # 全量 L0+L1+L2（真机浏览器）
    python3 scripts/bdms_release_gate.py --fast     # L0+L1（不启浏览器）
退出码透传：0=PASS（可人工审核） / 1=FAIL。
"""
import subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
ENGINE = REPO / "L2-infra" / "components" / "config" / "release_gate.py"

cmd = [sys.executable, str(ENGINE), "--component", "bdms-web"]
if "--fast" in sys.argv[1:]:
    cmd.append("--fast")
raise SystemExit(subprocess.run(cmd, cwd=str(REPO)).returncode)
