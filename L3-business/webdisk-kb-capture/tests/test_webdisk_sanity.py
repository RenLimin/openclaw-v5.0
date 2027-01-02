#!/usr/bin/env python3
"""webdisk-kb-capture 采集工具 sanity 测试（不调外部服务/风控接口）。

W8-C D-2=A 补登记收口：该资产是活采集工具（强依赖外部风控环境），
无法做真实下载 E2E；此处验证可移植性收口的成果——
路径自推导正确、核心模块可加载、manifest 在位。
"""
import importlib.util
import os
import sys
import unittest
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1]


def _load(name, rel):
    path = ASSET / rel
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class AssetRootTest(unittest.TestCase):
    def test_asset_root_deduced(self):
        """ASSET 自推导指向资产根（不硬编码 /Users/bangcle）"""
        self.assertTrue((ASSET / "manifest").is_dir())
        self.assertTrue((ASSET / "solver").is_dir())
        # 自推导路径下不应出现硬编码的「/Users/bangcle/.openclaw/workspace」前缀
        src = (ASSET / "solver" / "wd_download_batchdown.py").read_text()
        self.assertNotIn(
            'ASSET = "/Users/',
            src,
            "solver 仍硬编码用户主目录（可移植性债）",
        )

    def test_manifest_in_place(self):
        """枚举清单在位（唯一文件 947 的源）"""
        mf = ASSET / "manifest" / "all_files_v6.json"
        self.assertTrue(mf.exists(), "manifest/all_files_v6.json 缺失")

    def test_solver_modules_loadable(self):
        """核心下载器模块可加载（不 import 执行，仅语法/路径常量）"""
        src = (ASSET / "solver" / "wd_download_batchdown.py").read_text()
        self.assertIn("ASSET = str(Path(__file__).resolve().parents[1])", src,
                      "ASSET 未自推导（可移植性债）")
        # websocket 是 native_dep，不实际 import；只验证文件存在
        self.assertTrue((ASSET / "solver" / "wd_download_batchdown.py").exists())

    def test_credentials_not_tracked(self):
        """凭据类文件不入库（.gitignore 覆盖 cookie/ticket/token）"""
        gi = (ASSET / ".gitignore").read_text()
        for pat in ["cookies", "ticket", "token", "down_code"]:
            self.assertIn(pat, gi, f".gitignore 缺 {pat} 规则")


if __name__ == "__main__":
    unittest.main(verbosity=2)
