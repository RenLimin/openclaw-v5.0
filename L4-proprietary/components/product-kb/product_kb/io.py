"""
IO module: Price sheet import, document scanning, text extraction
"""
import os
import re
import json
import fnmatch
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path
import openpyxl
from docx import Document as DocxDocument
from pptx import Presentation
from PyPDF2 import PdfReader
from typing import List, Dict, Optional, Tuple, Any
from .db import ProductKBDB
from .identity import ProductIdentityService, canonical_key

# Regex for version extraction
VERSION_PATTERN = re.compile(r'[Vv](?:ersion)?\s*(\d+(?:\.\d+)+)')
VERSION_PATTERN2 = re.compile(r'(\d+(?:\.\d+)+)')


class PriceImporter:
    def __init__(self, db: ProductKBDB):
        self.db = db
        # 确保身份表就位（幂等）；身份服务用于导入幂等与跨源别名
        self.db.init_identity_tables()
        self.identity = ProductIdentityService(db)
        # Map raw line name to normalized code
        self.line_name_map = {
            "内容安全产品线": "content_security",
            "安全保护线": "security_protect",
            "安全保护产品线": "security_protect",
            "安全服务产品线": "security_service",
            "安全检测线": "security_detect",
            "安全监测线": "security_monitor",
            "物联网服务产品线": "iot_service",
            "安全产品": "security_product",
            "未分类": "uncategorized"
        }

    def normalize_line_name(self, raw_name: str) -> Tuple[str, str]:
        """Return (code, normalized name)"""
        for name, code in self.line_name_map.items():
            if raw_name.startswith(name) or name.startswith(raw_name):
                # Map "安全保护线" -> "安全保护产品线"; keep "安全服务产品线" as-is
                if raw_name.endswith("线") and not raw_name.endswith("产品线"):
                    display_name = raw_name[:-1] + "产品线"
                else:
                    display_name = raw_name
                return code, display_name
        # Fallback
        code = raw_name.lower().replace(" ", "_")
        return code, raw_name

    def extract_version(self, text: str) -> Optional[str]:
        """Extract version from text"""
        match = VERSION_PATTERN.search(text)
        if match:
            return match.group(1)
        match = VERSION_PATTERN2.search(text)
        if match:
            return match.group(1)
        return None

    def import_from_xlsx(self, xlsx_path: str) -> Dict[str, int]:
        """Import all SKUs from price sheet"""
        wb = openpyxl.load_workbook(xlsx_path, data_only=True)
        ws = wb.active

        stats = {
            "lines": 0,
            "categories": 0,
            "products": 0,
            "skus": 0
        }

        # Skip header row
        rows = list(ws.iter_rows(values_only=True))[1:]
        for row in rows:
            if len(row) < 17:
                continue  # Skip incomplete rows

            # Columns from price sheet (0-indexed):
            # 0: ID, 1:销售模式, 2:销售状态, 3:注意事项, 4:货物或应税服务名称,
            # 5:是否定制, 6:关联产品编码, 7:产品服务编码, 8:产品服务类别, 9:类别,
            # 10:产品服务名称, 11:产品服务型号, 12:产品服务单价, 13:报价基准,
            # 14:服务描述, 15:折扣类型, 16:产品线类别, 17:启用状态

            id_col = row[0]
            sale_mode = row[1] or "未指定"
            sale_status = row[2] or "未知"
            notes = row[3]
            full_name = row[4] or ""
            product_name = row[10] or full_name
            if not product_name:
                product_name = full_name
            product_code = row[7]
            category_name = row[9]
            sku_code = row[7]  # Use product service code as SKU code
            model = row[11]
            unit_price = row[12]
            if isinstance(unit_price, str):
                try:
                    unit_price = float(unit_price.replace(',', ''))
                except:
                    unit_price = None
            price_base = row[13]
            service_desc = row[14]
            discount_type = row[15]
            line_name_raw = row[16] or "未分类"
            enabled = row[17] or "启用"

            # Extract version from product name
            version = self.extract_version(product_name)

            # Determine product type from sale_mode
            product_type = "product"
            if "服务" in sale_mode:
                product_type = "service"
            elif "硬件" in sale_mode:
                product_type = "hardware"

            # Get or create product line
            line_code, line_display = self.normalize_line_name(line_name_raw)
            line_id = self.db.get_or_create_product_line(line_display, line_code, None)
            if "line_ids" not in stats:
                stats["line_ids"] = set()
            stats["line_ids"].add(line_id)
            stats["lines"] = len(stats["line_ids"])

            # Get or create category
            category_id = None
            if category_name and category_name.strip():
                category_id = self.db.get_or_create_category(line_id, category_name.strip())
                if "category_ids" not in stats:
                    stats["category_ids"] = set()
                stats["category_ids"].add(category_id)
                stats["categories"] = len(stats["category_ids"])

            # 定位既有产品：canonical_key 优先（幂等），名称精确匹配兜底
            pname = product_name.strip()
            product_id = None
            ident = self.identity.get_by_canonical(canonical_key(pname)) \
                if hasattr(self.identity, "get_by_canonical") else None
            if ident is not None:
                product_id = ident["product_id"]
            else:
                product = self.db.get_product_by_name(pname)
                if product:
                    product_id = product["id"]

            if product_id is None:
                # Create new product
                product_id = self.db.create_product(
                    line_id=line_id,
                    category_id=category_id,
                    family=(row[8] or "").strip() or None,
                    name=pname,
                    aliases=None,
                    code=product_code,
                    version_latest=version,
                    type_=product_type,
                    status=("第三方产品/服务" if "非梆梆" in product_name else (sale_status.strip() if sale_status else "正常销售")),
                    summary=service_desc
                )
                # 注册权威身份 + price_excel 跨源别名（原始名、编码）
                iid = self.identity.register(product_id, display_name=pname)
                self.identity.add_alias(iid, "price_excel", pname, 1.0)
                if product_code:
                    self.identity.add_alias(iid, "internal", str(product_code), 1.0)
                stats["products"] += 1
            else:
                # Update version if newer
                if version:
                    cur = self.db.get_product(product_id)
                    if not cur["version_latest"] or version > cur["version_latest"]:
                        self.db.update_product(product_id, version_latest=version)
                # 补登 price_excel 别名（历史产品首次经导入器时）
                iid_row = self.identity.get_by_product_id(product_id)
                if iid_row is not None and self.identity.resolve("price_excel", pname) is None:
                    self.identity.add_alias(iid_row["id"], "price_excel", pname, 1.0)

            # Create/update SKU
            sku_id = self.db.create_or_update_sku(
                product_id=product_id,
                sku_code=sku_code,
                model=model,
                unit_price=unit_price,
                price_base=price_base,
                discount_type=discount_type,
                sale_mode=sale_mode,
                sale_status=enabled,
                notes=notes,
                service_desc=service_desc
            )
            stats["skus"] += 1

        self.db.commit()
        wb.close()
        return stats


class DocScanner:
    def __init__(self, db: ProductKBDB, root_path: str, mapping: Optional[Dict] = None):
        self.db = db
        self.root_path = os.path.abspath(root_path)
        # Doc type mapping by file name pattern
        self.doc_type_map = [
            ("白皮书", "white_paper"),
            ("一指禅", "sales_note"),
            ("功能清单", "func_list"),
            ("常见问题", "faq"),
            ("FAQ", "faq"),
            ("用户手册", "manual"),
            ("安装手册", "manual"),
            ("维护手册", "manual"),
            ("操作手册", "manual"),
            ("使用手册", "manual"),
            ("手册", "manual"),
            ("技术白皮书", "tech_white_paper"),
            ("版本更新", "version_note"),
            ("更新说明", "version_note"),
            ("release note", "version_note"),
            (".pptx?", "ppt"),
            # 注意：.pdf 是格式(format)不是文档类型(doc_type)，禁止据此归类；
            # PDF 走前面的语义关键词（用户手册/白皮书…），无命中落 other。
        ]
        # 文档目录->产品显式映射 SSOT（anchors + links），DB gitignored 故规则随库
        self._mapping = mapping
        if self._mapping is None:
            cfg_path = Path(__file__).resolve().parent.parent / "config" / "doc_dir_mapping.json"
            if cfg_path.exists():
                try:
                    self._mapping = json.loads(cfg_path.read_text(encoding="utf-8"))
                except Exception:
                    self._mapping = {}
        self._skip_patterns = (self._mapping or {}).get("skip_patterns", [])
        self._dir_product_map = self._build_dir_product_map()

    def _build_dir_product_map(self) -> Dict[str, str]:
        """配置中 anchors+links 的 dir -> product name（longest-prefix 匹配）。"""
        m = self._mapping or {}
        out = {}
        for item in list(m.get("links", [])) + list(m.get("anchors", [])):
            d = str(item.get("dir", "")).strip().strip("/")
            name = item.get("product") or item.get("name")
            if d and name:
                out[d] = name
        return out

    def _is_excluded(self, rel_path: str) -> bool:
        """非产品文档（模板/价格表）按 skip_patterns 显式跳过。"""
        norm = rel_path.replace(os.sep, "/")
        base = os.path.basename(norm)
        return any(fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(base, pat)
                   for pat in self._skip_patterns)

    def _explicit_dir_match(self, rel_path: str) -> Optional[int]:
        """沿祖先目录链找配置显式映射（取最长前缀），产品按 name 解析。"""
        norm = rel_path.replace(os.sep, "/")
        best_prefix = None
        for d in self._dir_product_map:
            if norm == d or norm.startswith(d.rstrip("/") + "/"):
                if best_prefix is None or len(d) > len(best_prefix):
                    best_prefix = d
        if best_prefix is None:
            return None
        row = self.db.execute(
            "SELECT id FROM product WHERE name = ?",
            (self._dir_product_map[best_prefix],)).fetchone()
        return row["id"] if row else None

    def get_file_md5(self, path: str) -> str:
        hash_md5 = hashlib.md5()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def guess_doc_type(self, filename: str) -> str:
        filename_lower = filename.lower()
        for pattern, dtype in self.doc_type_map:
            if re.search(pattern, filename_lower):
                return dtype
        return "other"

    def extract_version(self, path: str) -> Optional[str]:
        """Try extract version from path"""
        name = os.path.basename(path)
        dirname = os.path.basename(os.path.dirname(path))
        for text in [name, dirname]:
            match = VERSION_PATTERN.search(text)
            if match:
                return match.group(1)
            match = VERSION_PATTERN2.search(text)
            if match:
                return match.group(1)
        return None

    def _strip_brackets(self, text: str) -> str:
        """Remove decorative brackets like 【梆梆安全】 and prefixes"""
        text = re.sub(r'[【\[\(（][^】\]\)）]*[】\]\)）]', '', text)
        return text.strip()

    # Generic suffixes/prefixes that differ between price sheet naming and
    # directory naming conventions
    GENERIC_WORDS = ["软件", "系统", "平台", "服务", "SDK", "sdk"]

    def _match_score(self, product_name: str, text: str) -> float:
        """Score how well a product name matches a text string (0 or positive)."""
        # Strip version suffix from product name
        base_name = re.sub(r'[Vv]\d+(?:\.\d+)*', '', product_name).strip()
        if len(base_name) >= 4 and base_name in text:
            return len(base_name)
        # Strip "梆梆安全" prefix
        stripped = base_name.replace("梆梆安全", "").replace("梆梆", "").strip()
        if len(stripped) >= 4 and stripped in text:
            return len(stripped) * 0.95
        # Fuzzy: strip generic suffix words from both sides and compare cores
        def core(s):
            for w in self.GENERIC_WORDS:
                s = s.replace(w, "")
            return re.sub(r'[\s（）()]', "", s)
        cn, tn = core(base_name), core(text)
        if len(cn) >= 4 and cn in tn:
            return len(cn) * 0.8
        return 0.0

    @staticmethod
    def _dir_chain(dirpath) -> List[str]:
        """把单个目录名或路径展开为祖先目录名链（自深而浅）。"""
        if not dirpath:
            return []
        if isinstance(dirpath, (list, tuple)):
            return [d for d in dirpath if d]
        parts = re.split(r"[\/]+", str(dirpath))
        return [d for d in parts if d and d not in (".",)]

    def fuzzy_match_product(self, filename: str, dirpath: Any = "") -> Optional[int]:
        """Match product by filename and directory name(s).

        Directory name is a strong signal: docs are organized in
        per-product directories, e.g. "红队攻防演练服务/".
        Filename is a secondary signal.

        dirpath 可传单目录名，也可传**祖先目录链**（list 或含分隔符的相对路径）：
        嵌套在 DEMO/POC/功能验证用例 等噪声子目录下的文档，产品线锚点目录可能在
        2~4 层之上，故对链上每个目录名都计分取最大（深层目录权重更高）。
        """
        if not hasattr(self, "_products_cache"):
            cursor = self.db.execute("SELECT id, name, family, aliases FROM product")
            self._products_cache = cursor.fetchall()

        clean_file = self._strip_brackets(filename)
        dirs = self._dir_chain(dirpath)
        best_id = None
        best_score = 0.0

        for row in self._products_cache:
            pid, name, family, aliases = row[0], row[1], row[2], row[3]
            score = 0.0
            alias_list = []
            if aliases:
                try:
                    alias_list = [a for a in json.loads(aliases) if a]
                except Exception:
                    alias_list = []

            def _dir_score(text: str, base: float) -> float:
                """深层目录权重高：链中越靠前（越深）乘数越大。"""
                best = 0.0
                for idx, d in enumerate(dirs):
                    w = base * (1.0 if idx == 0 else max(0.6, 1.0 - 0.15 * idx))
                    best = max(best, self._match_score(text, d) * w)
                return best

            # family (产品服务类别) is the product-family name; directory names
            # usually correspond to family or product name
            if family:
                score = max(score, _dir_score(family, 1.2))
                score = max(score, self._match_score(family, clean_file) * 1.1)
            score = max(score, _dir_score(name, 1.0))
            score = max(score, self._match_score(name, clean_file) * 0.9)
            for alias in alias_list:
                score = max(score, _dir_score(alias, 1.0))
                score = max(score, self._match_score(alias, clean_file) * 0.9)
            if score > best_score:
                best_score = score
                best_id = pid
        return best_id if best_score > 0 else None

    def scan_directory(self) -> Dict[str, Any]:
        """Scan all documents in root directory.

        Path-first upsert（支持增量覆盖更新）：
          1. 同路径 + 同 md5         -> unchanged，跳过
          2. 同路径 + md5 变了        -> replaced：更新行 + 删旧 chunks（触发重建索引）
          3. 新路径，md5 已在别处存在  -> duplicate（同内容副本），跳过，不产生重复行
          4. 新路径 + 新 md5          -> added
        """
        stats = {
            "total": 0,
            "skipped": 0,
            "added": 0,
            "updated": 0,      # unchanged（保留旧键名，兼容旧输出）
            "replaced": 0,
            "duplicate": 0,
            "unmatched": 0,
            "unmatched_files": []
        }

        # 纯文本白名单：运维脚本(sh/md/yml/json/xml/txt/csv/html/conf等)同样可切片检索
        supported_formats = {".docx", ".doc", ".xlsx", ".pptx", ".pdf",
                             ".sh", ".md", ".yml", ".yaml", ".json", ".xml",
                             ".txt", ".csv", ".html", ".htm", ".conf", ".cfg",
                             ".properties", ".example", ".noext"}

        for root, dirs, files in os.walk(self.root_path):
            for file in files:
                ext = os.path.splitext(file)[1].lower()
                if ext not in supported_formats:
                    stats["skipped"] += 1
                    continue
                stats["total"] += 1

                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, self.root_path)

                # 非产品文档（报告模板/价格表自身）按显式规则跳过，不计入 unmatched
                if self._is_excluded(rel_path):
                    stats["skipped"] += 1
                    continue

                md5 = self.get_file_md5(full_path)

                # 1/2. 先按落盘路径查（增量覆盖的核心：同路径才算同一文档）
                same_path = self.db.get_doc_by_path(full_path)
                if same_path:
                    if same_path["md5"] == md5:
                        stats["updated"] += 1
                        continue  # 内容未变
                    # 2. 同路径内容已变：更新行元数据 + 删旧 chunks，等 build-index 重建
                    dtype = self.guess_doc_type(file)
                    version = self.extract_version(full_path)
                    self.db.update_doc_asset(
                        same_path["id"], md5=md5, doc_type=dtype,
                        version=version, file_name=file, relative_path=rel_path)
                    self.db.delete_doc_chunks(same_path["id"])
                    stats["replaced"] += 1
                    continue

                # 3. 新路径，但相同内容已在别的路径入库（同内容副本）-> 不重复入库
                if self.db.get_doc_by_md5(md5):
                    stats["duplicate"] += 1
                    continue

                # 匹配优先级：配置显式目录映射 > 模糊匹配（文件名 + 祖先目录链）
                product_id = self._explicit_dir_match(rel_path)
                if not product_id:
                    dir_chain = os.path.relpath(root, self.root_path).split(os.sep)
                    product_id = self.fuzzy_match_product(file, dir_chain)
                if not product_id:
                    stats["unmatched"] += 1
                    stats["unmatched_files"].append(full_path)
                    continue

                # Extract version
                version = self.extract_version(full_path)

                # Guess doc type
                dtype = self.guess_doc_type(file)

                # Create doc asset
                doc_id = self.db.create_doc_asset(
                    product_id=product_id,
                    doc_type=dtype,
                    original_path=full_path,
                    relative_path=rel_path,
                    file_name=file,
                    version=version,
                    format_=ext.lstrip('.'),
                    md5=md5
                )
                stats["added"] += 1

        self.db.commit()
        return stats


class TextExtractor:
    @staticmethod
    def extract_text(path: str) -> Optional[str]:
        """Extract text from document based on format"""
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in (".docx", ".doc"):
                # .doc 实为多种容器：HTML 伪装 / Confluence RFC822 邮件 / OLE2 旧版 / zip。按文件头路由。
                with open(path, "rb") as f:
                    head = f.read(512)
                low = head.lstrip()[:5].lower()
                if low in (b"<html", b"<!doc", b"<htm") or head.lstrip()[:5] == b"<?xml":
                    # HTML 伪装的 .doc：剥标签取正文
                    return TextExtractor.extract_plaintext(path)
                if TextExtractor._looks_rfc822(head):
                    # Confluence 导出 quoted-printable HTML 邮件
                    return TextExtractor._extract_rfc822(path)
                if head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
                    # OLE2 旧版 .doc：python-docx 不支持，soffice 权威转换
                    return TextExtractor._convert_via_soffice(path, "txt:Text")
                if head[:4] == b"PK\x03\x04":
                    return TextExtractor.extract_docx(path)
                # 其余（纯文本/未知）：走纯文本提取（仍受二进制/密文守卫约束）
                return TextExtractor.extract_plaintext(path)
            elif ext == ".xlsx":
                return TextExtractor.extract_xlsx(path)
            elif ext == ".xls":
                return TextExtractor.extract_xls(path)
            elif ext in (".pptx", ".ppt"):
                if ext == ".ppt":
                    with open(path, "rb") as f:
                        _h = f.read(8)
                    if _h[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
                        return TextExtractor._convert_via_soffice(path, "txt:Text")
                return TextExtractor.extract_pptx(path)
            elif ext == ".pdf":
                return TextExtractor.extract_pdf(path)
            elif ext in (".sh", ".md", ".yml", ".yaml", ".json", ".xml",
                         ".txt", ".csv", ".html", ".htm", ".conf", ".cfg",
                         ".properties", ".example", ".noext", "",
                         # 源码/脚本/工程文件（纯文本，可切片入 RAG）
                         ".java", ".go", ".py", ".js", ".ts", ".c", ".h", ".cpp",
                         ".hpp", ".rs", ".rb", ".php", ".kt", ".swift", ".sql",
                         ".ini", ".toml", ".env", ".gradle", ".mod", ".sum",
                         ".har", ".list", ".log", ".rst", ".text", ".markdown",
                         ".sh-boc-data-push", ".sh-boc-data-backup",
                         ".conf-国内", ".conf-海外", ".bak-original"):
                return TextExtractor.extract_plaintext(path)
            else:
                return None
        except Exception as e:
            print(f"Error extracting {path}: {e}")
            return None

    @staticmethod
    def _docx_raw_text(path: str) -> str:
        """容错兜底：坏内嵌图导致 python-docx 崩溃时，直接读 word/document.xml 取正文。"""
        import zipfile
        import html as _html
        try:
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
        except Exception:
            return ""
        # 段落边界转换行，再抽 <w:t>
        xml = xml.replace("</w:p>", "\n")
        # w:t 后必须紧跟 > 或空白属性，避免误匹配 <w:tblPr>/<w:tblGrid> 等表格标签
        parts = re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", xml, re.S)
        return "\n".join(_html.unescape(t) for t in parts if t.strip())

    @staticmethod
    def extract_plaintext(path: str) -> str:
        """纯文本/代码/配置文件抽取（UTF-8 优先，GBK 兜底；二进制乱码截断防污染）。"""
        # 二进制魔数守卫：扩展名可能误导（如 .har 实为 gzip），命中即不抽，防乱码入 RAG
        try:
            with open(path, "rb") as _f:
                _magic = _f.read(8)
        except OSError:
            return ""
        _BIN_MAGIC = (
            b"\x1f\x8b",                     # gzip
            b"PK\x03\x04", b"PK\x05\x06",  # zip
            b"\xd0\xcf\x11\xe0",           # OLE2
            b"\x89PNG", b"GIF8", b"\xff\xd8\xff",  # png/gif/jpg
            b"%PDF", b"7z\xbc\xaf\x27\x1c", b"BZh", b"\xfd7zXZ",
        )
        if any(_magic.startswith(m) for m in _BIN_MAGIC):
            return ""
        for enc in ("utf-8", "gbk", "latin-1"):
            try:
                raw = open(path, "rb").read().decode(enc)
                break
            except (UnicodeDecodeError, OSError):
                continue
        else:
            return ""
        # 密文/密钥守卫：latin-1 等兜底会把 base64 密文"假解码"成可读字符串。
        # 判据：出现超长无分隔 base64/hex token（正常代码/配置/文档不会有 >=48 连写
        # 的 [A-Za-z0-9+/=_-]）且几乎无自然语言（CJK/中文标点），判为密文，拒绝入 RAG。
        cjk = len(re.findall(r"[\u4e00-\u9fff]", raw))
        long_tokens = re.findall(r"[A-Za-z0-9+/=_\-]{48,}", raw)
        if cjk < 8 and long_tokens:
            longest = max((len(t) for t in long_tokens), default=0)
            if longest >= 64 or sum(len(t) for t in long_tokens) / max(len(raw), 1) > 0.25:
                return ""
        # 控制字符清洗，保留可读文本
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", raw)
        # HTML 伪装文件（Word 网页另存）：剥离标签取正文
        if text.lstrip().lower().startswith("<html") or "<html" in text[:200].lower():
            text = TextExtractor._html_to_text(text)
        return text[:200_000]

    @staticmethod
    def _html_to_text(h: str) -> str:
        """HTML 剥离标签转纯文本（Word 网页另存的 .doc/.html 用）。"""
        import html as _html
        h = re.sub(r"<script[^>]*>.*?</script>", "", h, flags=re.S | re.I)
        h = re.sub(r"<style[^>]*>.*?</style>", "", h, flags=re.S | re.I)
        h = re.sub(r"</?(p|div|br|tr|li|h[1-6]|table|td|th)[^>]*>", "\n", h, flags=re.I)
        h = re.sub(r"<[^>]+>", "", h)
        h = _html.unescape(h)
        h = re.sub(r"\n{3,}", "\n\n", h)
        return h.strip()

    @staticmethod
    def _soffice_bin() -> Optional[str]:
        """soffice 绝对路径兜底（AGENTS 外部 CLI 红线：不靠裸 PATH）。"""
        found = shutil.which("soffice") or shutil.which("libreoffice")
        for cand in (found, "/opt/homebrew/bin/soffice", "/usr/bin/soffice",
                     "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
            if cand and os.path.exists(cand):
                return cand
        return None

    @staticmethod
    def _convert_via_soffice(path: str, to_filter: str) -> str:
        """OLE2 旧版 .doc/.xls/.ppt 经 LibreOffice/soffice 权威转换为 txt/csv。

        - 仅在调用方已确认文件头（OLE2）后进入；输出落到 mktemp 临时目录，读完即删。
        - soffice 不可用/转换失败/空结果一律返回 ""（fail-closed，绝不造假文本）。
        """
        soffice = TextExtractor._soffice_bin()
        if not soffice:
            print(f"  soffice 不可用，无法权威转换: {os.path.basename(path)}")
            return ""
        target_ext = "csv" if to_filter.startswith("csv") else "txt"
        tmpdir = tempfile.mkdtemp(prefix="soffice_conv_")
        try:
            # --convert-to <filter>:<infilter>，--outdir 临时目录；文件名与源同名换后缀
            r = subprocess.run(
                [soffice, "--headless", "--convert-to", to_filter,
                 "--outdir", tmpdir, path],
                capture_output=True, timeout=180,
            )
            if r.returncode != 0:
                print(f"  soffice 转换失败 rc={r.returncode}: {os.path.basename(path)}")
                return ""
            stem = os.path.splitext(os.path.basename(path))[0]
            out = os.path.join(tmpdir, stem + "." + target_ext)
            if not os.path.exists(out):
                # 某些 filter 命名差异：取目录里唯一新文件
                cands = [os.path.join(tmpdir, f) for f in os.listdir(tmpdir)]
                out = cands[0] if len(cands) == 1 else ""
            if not out or not os.path.exists(out):
                return ""
            raw = open(out, "rb").read()
        except subprocess.TimeoutExpired:
            print(f"  soffice 转换超时: {os.path.basename(path)}")
            return ""
        except Exception as e:
            print(f"  soffice 转换异常: {e}")
            return ""
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        for enc in ("utf-8", "gbk", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            return ""
        return text[:200_000].strip()

    @staticmethod
    def _looks_rfc822(head: bytes) -> bool:
        """识别 Confluence 导出的 RFC822/MIME 邮件（quoted-printable HTML）。"""
        low = head[:512].lower()
        markers = (b"message-id:", b"mime-version", b"content-type: multipart/",
                   b"content-transfer-encoding: quoted-printable", b"x-")
        return sum(1 for m in markers if m in low) >= 2 or low.startswith(b"from ")

    @staticmethod
    def _extract_rfc822(path: str) -> str:
        """解析 RFC822/MIME 邮件：取正文 part，HTML 走 _html_to_text，纯文本直取。"""
        import email
        from email import policy
        try:
            with open(path, "rb") as f:
                msg = email.message_from_binary_file(f, policy=policy.default)
        except Exception as e:
            print(f"  RFC822 解析失败: {e}")
            return ""
        html_parts, text_parts = [], []
        if msg.is_multipart():
            parts = msg.walk()
        else:
            parts = [msg]
        for part in parts:
            if part.is_multipart():
                continue
            ctype = (part.get_content_type() or "").lower()
            disp = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            try:
                payload = part.get_content()  # policy.default 自动解码 quoted-printable/base64
            except Exception:
                payload = part.get_payload(decode=True)
                if isinstance(payload, bytes):
                    payload = payload.decode("utf-8", "ignore")
            if not payload:
                continue
            if ctype == "text/html":
                html_parts.append(str(payload))
            elif ctype == "text/plain":
                text_parts.append(str(payload))
        body = "\n".join(html_parts) if html_parts else "\n".join(text_parts)
        if html_parts:
            body = TextExtractor._html_to_text(body)
        return body[:200_000].strip()

    @staticmethod
    def extract_xls(path: str) -> str:
        """旧版 .xls：先试 openpyxl（兼容实为 zip/xlsx 的伪装），空再用 soffice 转 csv。"""
        # zip(OOXML) 伪装：openpyxl 可直接读
        try:
            with open(path, "rb") as f:
                _h = f.read(8)
            if _h[:4] == b"PK\x03\x04":
                text = TextExtractor.extract_xlsx(path)
                if text.strip():
                    return text
            if _h[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
                return TextExtractor._convert_via_soffice(path, "csv:Text - txt - csv (StarCalc)")
        except Exception as e:
            print(f"  xls 路由异常: {e}")
        # 兜底再试 xlsx 解析
        return TextExtractor.extract_xlsx(path)

    @staticmethod
    def extract_docx(path: str) -> str:
        try:
            doc = DocxDocument(path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            text = "\n\n".join(paragraphs)
            if text.strip():
                return text
        except Exception as e:
            print(f"  docx 主提取失败，转 raw XML 兜底: {e}")
        return TextExtractor._docx_raw_text(path)

    @staticmethod
    def _xlsx_raw_text(path: str) -> str:
        """容错兜底：openpyxl 因非法 XML 失败时，直接正则抽 sharedStrings + 各 sheet 文本。"""
        import zipfile
        import html as _html
        out = []
        try:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                srcs = []
                if "xl/sharedStrings.xml" in names:
                    srcs.append(z.read("xl/sharedStrings.xml").decode("utf-8", "ignore"))
                for n in names:
                    if n.startswith("xl/worksheets/") and n.endswith(".xml"):
                        srcs.append(z.read(n).decode("utf-8", "ignore"))
        except Exception:
            return ""
        for xml in srcs:
            xml = xml.replace("</row>", "\n")
            for t in re.findall(r"<t[^>]*>(.*?)</t>|<v[^>]*>(.*?)</v>", xml, re.S):
                val = t[0] or t[1]
                if val and val.strip():
                    out.append(_html.unescape(val).strip())
        return "\n".join(out)

    @staticmethod
    def extract_xlsx(path: str) -> str:
        try:
            wb = openpyxl.load_workbook(path, data_only=True)
            text_blocks = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    row_text = " | ".join([str(cell) for cell in row if cell is not None])
                    if row_text.strip():
                        text_blocks.append(row_text)
            wb.close()
            text = "\n".join(text_blocks)
            if text.strip():
                return text
        except Exception as e:
            print(f"  xlsx 主提取失败，转 raw XML 兜底: {e}")
        return TextExtractor._xlsx_raw_text(path)

    @staticmethod
    def extract_pptx(path: str) -> str:
        prs = Presentation(path)
        text_blocks = []
        for slide in prs.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    text_blocks.append(shape.text)
        prs = None
        return "\n\n".join(text_blocks)

    @staticmethod
    def _tesseract_bin() -> Optional[str]:
        """tesseract 绝对路径兜底（AGENTS 外部 CLI 红线：不靠裸 PATH）。"""
        found = shutil.which("tesseract")
        for cand in (found, "/opt/homebrew/bin/tesseract",
                     "/usr/local/bin/tesseract", "/usr/bin/tesseract"):
            if cand and os.path.exists(cand) and os.access(cand, os.X_OK):
                return cand
        return None

    @staticmethod
    def _ocr_pdf(path: str, lang: str = "chi_sim+eng", dpi: int = 200) -> Optional[str]:
        """扫描图片型 PDF 的 OCR 兜底：PyMuPDF 逐页渲染 → tesseract 识别。

        临时 PNG 放 PDF 同目录（容器 python 的 /tmp 与宿主 tesseract 不互通，实测
        2026-12-14）；处理完即删。tesseract/pymupdf 缺失时安静返回 None，不拖垮主流程。
        """
        tess = TextExtractor._tesseract_bin()
        if not tess:
            return None
        try:
            import pymupdf
        except Exception:
            try:
                import fitz as pymupdf
            except Exception:
                return None
        texts = []
        pdf_dir = os.path.dirname(os.path.abspath(path))
        try:
            doc = pymupdf.open(path)
        except Exception:
            return None
        try:
            for page in doc:
                try:
                    pix = page.get_pixmap(dpi=dpi)
                except Exception:
                    continue
                fd, img_path = tempfile.mkstemp(suffix=".png", prefix=".ocr_", dir=pdf_dir)
                os.close(fd)
                try:
                    pix.save(img_path)
                    r = subprocess.run(
                        [tess, img_path, "stdout", "-l", lang],
                        capture_output=True, timeout=120)
                    txt = r.stdout.decode("utf-8", errors="ignore").strip()
                    if txt:
                        texts.append(txt)
                except Exception:
                    continue
                finally:
                    try:
                        os.unlink(img_path)
                    except OSError:
                        pass
        finally:
            doc.close()
        return "\n\n".join(texts) if texts else None

    @staticmethod
    def extract_pdf(path: str) -> str:
        reader = PdfReader(path)
        text_blocks = []
        for page in reader.pages:
            text = page.extract_text()
            if text and text.strip():
                text_blocks.append(text)
        direct = "\n\n".join(text_blocks).strip()
        # 文本层过薄（扫描件）→ OCR 兜底（2026-12-14：32 篇证书/专利/检测报告全图片型）
        if len(direct) < 20:
            ocr = TextExtractor._ocr_pdf(path)
            if ocr and len(ocr.strip()) >= 20:
                return ocr
        return direct
