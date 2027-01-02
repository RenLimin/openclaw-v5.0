"""L4 delivery-center → L2 browser-automation 单点桥（W7-C / C9 收敛）。

三处 collector（oa_collector ×2、ones_collector ×1）原本各写一份
``browser_session`` 导入回退 + ``BrowserBatch`` adapter factory 注入，
现收敛到本模块——**跨层 sys.path 仅此一处**（ADR-202701-041 cat2 登记点）。

依赖方向：L4 collector →（本模块唯一穿透点）→ L2 browser-automation/scripts。
browser_session 不反向 import bdms；adapter 经 factory 注入（W7-C 批次A）。

消除路径：C8/L3 建设窗口将 L2 浏览器能力打包为可安装包后，本模块删除，
collector 直接 import 安装包（届时 ADR-041 cat2 再减一项）。
"""

from __future__ import annotations

from pathlib import Path

# 与 collectors/ 同深度：parents[7] = 仓库根
_L2_BROWSER_SCRIPTS = (
    Path(__file__).resolve().parents[7]
    / "L2-infra"
    / "components"
    / "browser-automation"
    / "scripts"
)


def load_browser_batch():
    """导入 L2 ``BrowserBatch``。

    优先使用运行环境已有 ``browser_session``（如已安装/已入 path）；
    失败则回退到同仓 L2 scripts（本模块唯一 sys.path 穿透点）。
    """
    try:
        from browser_session import BrowserBatch
    except ImportError:
        import sys

        sys.path.insert(0, str(_L2_BROWSER_SCRIPTS))
        from browser_session import BrowserBatch
    return BrowserBatch


def make_batch():
    """构造批处理会话：BrowserBatch + bdms BrowserAdapter 工厂注入。

    浏览器依赖延迟导入（collector 模块 import 时不触发 Chrome/playwright 装载）。
    """
    # W7-C 批次A：依赖反转——browser_session 不 import bdms，adapter 经 factory 注入
    from bdms.modules.integration.adapters.browser_adapter import (
        BrowserAdapter as _BdmsAdapter,
    )

    return load_browser_batch()(adapter_factory=_BdmsAdapter)
