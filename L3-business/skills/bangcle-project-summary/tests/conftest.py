"""共享 fixture / 路径解析。

契约校验器在仓库根 L2-infra；沙箱镜像若缺该层则优雅 skip（环境布局差异，
非资产缺陷），真实仓库全绿——承接资产展示 G1 的处置（skipif 降级而非红）。
"""
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parent.parent          # bangcle-project-summary/
REPO_ROOT = SKILL_DIR.parent.parent.parent                  # 仓库根
CONTRACT = REPO_ROOT / "L2-infra" / "prompts" / "tools" / "check_answer_contract.py"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))    # tests/（factories）


@pytest.fixture()
def contract_checker():
    if not CONTRACT.exists():
        pytest.skip(f"L2-infra 契约校验器缺失（沙箱镜像）：{CONTRACT}")
    return CONTRACT
