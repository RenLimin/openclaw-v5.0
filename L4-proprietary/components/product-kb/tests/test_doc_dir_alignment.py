"""文档目录-产品对齐测试：祖先目录链匹配 + 显式映射 + skip + 锚点幂等。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from product_kb.db import ProductKBDB
from product_kb.io import DocScanner
from product_kb.identity import ProductIdentityService

COMPONENT_DIR = Path(__file__).resolve().parent.parent


def _make_db(dbp):
    db = ProductKBDB(dbp)
    db.connect()
    db.init_db()
    db.init_identity_tables()
    lid = db.get_or_create_product_line("安全保护产品线", "security_protect")
    # 主产品 + 一个名字毫不相干的产品（验证不会乱认领）
    pid = db.create_product(line_id=lid, category_id=None,
                            family="AndroidSDK加固", name="AndroidSDK加固软件V7.0",
                            aliases=None, code=None, version_latest="7.0",
                            type_="product", status="正常销售", summary=None)
    db.create_product(line_id=lid, category_id=None,
                      family="其他", name="梆梆密盾密钥安全保护软件V4.0",
                      aliases=None, code=None, version_latest="4.0",
                      type_="product", status="正常销售", summary=None)
    svc = ProductIdentityService(db)
    iid = svc.register(pid, display_name="AndroidSDK加固软件V7.0")
    svc.add_alias(iid, "price_excel", "AndroidSDK加固软件V7.0", 1.0)
    return db, pid


class AncestorMatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dbp = os.path.join(self.tmp, "t.db")
        self.db, self.pid = _make_db(self.dbp)
        # 空映射：关闭显式规则，只测祖先链模糊匹配
        self.sc = DocScanner(self.db, self.tmp, mapping={})

    def tearDown(self):
        self.db.close()

    def test_nested_demo_dir_matches_via_ancestor_chain(self):
        """DEMO/AAR全策略Demo/ 下文档：直接父目录是噪声，祖先链含 Android SDK加固。"""
        chain = ["安全保护产品线", "Android SDK加固", "03-SDK-SO加固",
                 "DEMO", "AAR全策略Demo"]
        # 真实调用形态：relpath(root).split(sep) 自深而浅 -> 反转模拟
        got = self.sc.fuzzy_match_product("SDK加固前后代码对比报告-aar.pptx",
                                          list(reversed(chain)))
        self.assertEqual(got, self.pid)

    def test_single_dirname_still_works(self):
        got = self.sc.fuzzy_match_product("x.docx", "Android SDK加固")
        self.assertEqual(got, self.pid)

    def test_no_false_match(self):
        got = self.sc.fuzzy_match_product("随机文档.docx", ["完全无关目录"])
        self.assertIsNone(got)


class ExplicitMappingAndSkipTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dbp = os.path.join(self.tmp, "t.db")
        self.db, self.sdk_pid = _make_db(self.dbp)
        # link 目标产品
        self.linked_pid = self.db.create_product(
            line_id=1, category_id=None, family="红队",
            name="国家重大活动网络安全保障服务", aliases=None, code=None,
            version_latest=None, type_="service", status="正常销售", summary=None)
        mapping = {
            "skip_patterns": ["*/安服报告模版/*", "梆梆_产品价格查询-*.xlsx"],
            "links": [{"dir": "安全服务产品线/红队攻防演练服务",
                       "product": "国家重大活动网络安全保障服务"}],
            "anchors": [],
        }
        self.sc = DocScanner(self.db, self.tmp, mapping=mapping)

    def tearDown(self):
        self.db.close()

    def _write(self, rel, content=b"x"):
        fp = Path(self.tmp) / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_bytes(content)

    def test_explicit_link_wins(self):
        rel = "安全服务产品线/红队攻防演练服务/红队方案.pptx"
        self.assertEqual(self.sc._explicit_dir_match(rel), self.linked_pid)

    def test_skip_patterns(self):
        self.assertTrue(self.sc._is_excluded(
            "安全服务产品线/安服报告模版/漏扫报告模版/x/index.pdf"))
        self.assertTrue(self.sc._is_excluded("梆梆_产品价格查询-2026-09-08.xlsx"))
        self.assertFalse(self.sc._is_excluded(
            "安全保护产品线/Android SDK加固/手册.docx"))

    def test_scan_unmatched_zero_with_mapping(self):
        # 显式 link 目录的文档应入库到 link 目标
        self._write("安全服务产品线/红队攻防演练服务/红队攻防演练服务白皮书.docx")
        # 模板被跳过
        self._write("安全服务产品线/安服报告模版/漏扫报告模版/a/index.pdf")
        # 根目录价格表被跳过
        self._write("梆梆_产品价格查询-2026-09-08.xlsx")
        stats = self.sc.scan_directory()
        self.assertEqual(stats["unmatched"], 0, stats["unmatched_files"])
        self.assertEqual(stats["added"], 1)
        self.assertGreaterEqual(stats["skipped"], 2)


class AnchorAlignmentScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dbp = os.path.join(self.tmp, "t.db")
        db, _ = _make_db(self.dbp)
        db.close()
        self.cfg = Path(self.tmp) / "mapping.json"
        self.cfg.write_text(json.dumps({
            "anchors": [{"dir": "安全服务产品线/红队攻防演练服务",
                         "line_code": "security_service", "type": "service",
                         "family": "红队攻防演练服务", "name": "红队攻防演练服务",
                         "reason": "test"}],
            "links": [],
        }), encoding="utf-8")
        # 补安全服务产品线
        db = ProductKBDB(self.dbp); db.connect()
        db.get_or_create_product_line("安全服务产品线", "security_service")
        db.close()

    def _run(self, *extra):
        return subprocess.run(
            [sys.executable, str(COMPONENT_DIR / "scripts/align_doc_anchors.py"),
             "--db", self.dbp, "--config", str(self.cfg), *extra],
            capture_output=True, text=True, cwd=str(COMPONENT_DIR))

    def test_create_then_idempotent(self):
        r1 = self._run()
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertIn("anchors created: 1", r1.stdout)
        r2 = self._run()
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("existed: 1", r2.stdout)
        # 无 SKU、状态为文档归档
        db = ProductKBDB(self.dbp); db.connect()
        row = db.execute(
            "SELECT id, status FROM product WHERE name='红队攻防演练服务'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["status"], "文档归档")
        nsku = db.execute("SELECT COUNT(*) c FROM sku").fetchone()["c"]
        self.assertEqual(nsku, 0)
        db.close()

    def test_dry_run_creates_nothing(self):
        r = self._run("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        db = ProductKBDB(self.dbp); db.connect()
        row = db.execute(
            "SELECT COUNT(*) c FROM product WHERE name='红队攻防演练服务'").fetchone()
        self.assertEqual(row["c"], 0)
        db.close()


if __name__ == "__main__":
    unittest.main()
