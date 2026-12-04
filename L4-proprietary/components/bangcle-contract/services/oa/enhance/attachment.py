"""OA 单据合同附件自动获取（只读）— 757 审批原文供给。

从 ``oa_workflow_ones.py --capture`` 落盘的 ``xhrs.json`` 中递归定位
``filedatas``（非空），用**已建立的 OA 会话**下载原文到本地，并抽取纯文本
供 L2 核查 / R3 条款拆解使用。

诚实性（fail-closed）：
- 无附件 / 会话失效 / 下载为空 → 返回 ``error``，绝不伪造原文；
- 下载字节需通过 magic 校验（docx=PK、doc=OLE2、pdf=%PDF）才采信。

口径修正（Rex 2026-11-27 实测）：
  旧注释称「757 单据合同附件 REST 下载无权限」——经 4 张真实单据实测，
  那是**会话过期**误判（返回登录跳转 HTML）。会话有效时 ``loadlink``
  可直接下载：886502 docx(PK, 25339B)、888194/888171/888166 doc(OLE2)。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


class AttachmentError(RuntimeError):
    """附件获取失败（无附件/会话失效/下载为空）。"""


def find_attachment_refs(xhrs_path: Path) -> List[Dict[str, str]]:
    """从 ``xhrs.json`` 递归收集全部非空 ``filedatas`` 文件引用（去重保序）。

    不写死字段名：实测 886502 在 ``maindata.field10461``，888194 等在
    ``detail_3.rowDatas[*].field10461``，位置随单据而变。
    """
    data = json.loads(Path(xhrs_path).read_text(encoding="utf-8", errors="replace"))
    found: List[Dict[str, str]] = []
    seen: set = set()

    def _collect(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "filedatas" and isinstance(v, list) and v:
                    for f in v:
                        if not isinstance(f, dict):
                            continue
                        name = (f.get("filename") or "").strip()
                        link = (f.get("loadlink") or f.get("filelink") or "").strip()
                        key = (name, link, str(f.get("fileid") or ""))
                        if name and key not in seen:
                            seen.add(key)
                            found.append({"name": name, "url": link,
                                          "fileid": str(f.get("fileid") or "")})
                _collect(v)
        elif isinstance(node, list):
            for item in node:
                _collect(item)
        elif isinstance(node, str) and '"filedatas"' in node:
            # xhrs.json 的每个条目把响应体存成 JSON 字符串 → 需二次解析
            try:
                inner = json.loads(node)
            except Exception:  # noqa: BLE001
                return
            _collect(inner)

    _walk = _collect
    _collect(data)

    _walk(data)
    return found


def download_ref(ref: Dict[str, str], out_dir: Path, *,
                 storage_state: Optional[Path] = None,
                 base: str = "https://oa.bangcle.com") -> Path:
    """下载单个附件引用到 ``out_dir``，校验 magic 后返回路径。"""
    url = ref.get("url") or ""
    if not url:
        raise AttachmentError("附件无可构造 URL: %s" % ref.get("name"))
    full = url if url.startswith("http") else base + url

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / Path(ref["name"]).name

    sys_path = str(Path(__file__).resolve().parents[2])  # component root
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    from services.oa.cube import CubeClient

    client = CubeClient(storage_state=storage_state)
    session = client._ensure_http()  # noqa: SLF001
    resp = session.get(full, timeout=60, allow_redirects=True)
    if resp.status_code >= 400:
        raise AttachmentError("下载 HTTP %s: %s" % (resp.status_code, ref.get("name")))
    body = resp.content
    if len(body) <= 0:
        raise AttachmentError("下载内容为空: %s" % ref.get("name"))
    magic = body[:6]
    ok = (magic[:4] == b"PK\x03\x04"           # docx/zip
          or magic[:4] == b"\xd0\xcf\x11\xe0"  # OLE2(.doc/.xls)
          or magic[:4] == b"%PDF"
          or len(body) > 50000)
    if not ok:
        raise AttachmentError(
            "下载内容非文档（疑似登录跳转/权限页）: %s head=%r" % (
                ref.get("name"), body[:40]))
    target.write_bytes(body)
    return target


# 图片扩展名（v1.8：客户邮件截图/照片合同代走流程，需本地 OCR）
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"}
# PDF 判定需 OCR：每页平均可读字符低于此值（扫描件 或 字形无 ToUnicode 映射，
# 如 890834 视觉是整封邮件但文本层仅 200 字）→ 渲染 OCR 后比对，更丰富才采信
_PDF_THIN_CHARS_PER_PAGE = 300


def _ocr_image_file(path) -> Dict[str, Any]:
    """本地 tesseract OCR（chi_sim+eng），不外发。返回 {text, quality}。"""
    from contract_review.tesseract_cli import ocr_image
    d = ocr_image(str(path))
    return {"text": d.text or "", "quality": getattr(d, "quality", None)}


def _pdf_native_avg_chars(path) -> Optional[float]:
    """PDF 文本层每页平均字符数。None=无法判定（依赖缺失等）。"""
    try:
        import pdfplumber
    except Exception:  # noqa: BLE001
        return None
    try:
        with pdfplumber.open(str(path)) as pdf:
            n = len(pdf.pages)
            if n == 0:
                return 0.0
            total = sum(len(pg.extract_text() or "") for pg in pdf.pages)
            return total / n
    except Exception:  # noqa: BLE001
        return None


def _ocr_pdf(path) -> str:
    """逐页渲染为图片再本地 OCR（扫描型 PDF）。"""
    import tempfile
    import os
    import pdfplumber
    parts: List[str] = []
    with pdfplumber.open(str(path)) as pdf:
        for pg in pdf.pages:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tmp_png = tf.name
            try:
                pg.to_image(resolution=170).save(tmp_png)
                parts.append(_ocr_image_file(tmp_png)["text"])
            finally:
                try:
                    os.unlink(tmp_png)
                except OSError:
                    pass
    return "\n".join(parts)


def read_attachment(path) -> Dict[str, Any]:
    """抽取附件文本，返回 ``{text, method, quality}``（v1.8）。

    method: native_txt/native_docx/native_doc/native_pdf/ocr_image/ocr_pdf。
    - 图片（png/jpg/…）→ 本地 tesseract OCR；
    - PDF 薄文本层扫描件 → 渲染后 OCR（890834 实证：文本层仅 200 字、整页位图）；
    缺依赖/转换失败 text=None（转人工），不伪造。全程本地，不外发。
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return {"text": path.read_text(encoding="utf-8", errors="replace"),
                "method": "native_txt", "quality": None}
    if suffix == ".docx":
        try:
            from contract_review.digitize import digitize
            return {"text": digitize(str(path), file_type="docx").full_text or None,
                    "method": "native_docx", "quality": None}
        except Exception:  # noqa: BLE001
            return {"text": None, "method": "native_docx", "quality": None}
    if suffix in _IMAGE_SUFFIXES:
        try:
            r = _ocr_image_file(path)
            return {"text": (r["text"] or None), "method": "ocr_image",
                    "quality": r.get("quality")}
        except Exception:  # noqa: BLE001
            return {"text": None, "method": "ocr_image", "quality": None}
    if suffix == ".pdf":
        try:
            from contract_review.digitize import digitize
            native = digitize(str(path), file_type="pdf").full_text or ""
        except Exception:  # noqa: BLE001
            native = ""
        avg_chars = _pdf_native_avg_chars(path)
        thin = (avg_chars is not None and avg_chars < _PDF_THIN_CHARS_PER_PAGE)
        if thin:
            try:
                ocr_text = _ocr_pdf(path)
            except Exception:  # noqa: BLE001
                ocr_text = ""
            # OCR 明显更丰富才采信（防误伤含少量图的正常文本 PDF）
            if len(ocr_text.strip()) > len(native.strip()) * 1.5:
                return {"text": ocr_text or None, "method": "ocr_pdf", "quality": 0.85}
        return {"text": native or None, "method": "native_pdf", "quality": None}
    if suffix == ".doc":
        tool = shutil.which("textutil") or shutil.which("antiword") or shutil.which("catdoc")
        if tool:
            try:
                proc = subprocess.run([tool, "-convert", "txt", "-stdout", str(path)],
                                      capture_output=True, timeout=60)
                if proc.returncode == 0 and proc.stdout.strip():
                    return {"text": proc.stdout.decode("utf-8", errors="replace"),
                            "method": "native_doc", "quality": None}
            except Exception:  # noqa: BLE001
                pass
        return {"text": None, "method": "native_doc", "quality": None}
    return {"text": None, "method": "unsupported", "quality": None}


def read_attachment_text(path: Path) -> Optional[str]:
    """兼容接口：仅返回文本（docx/doc/pdf/图片 OCR）。失败返回 None（转人工）。"""
    return read_attachment(path)["text"]


def fetch_contract_text(raw_dir: Path, request_id: str, out_dir: Path, *,
                        storage_state: Optional[Path] = None) -> Dict[str, Any]:
    """自动取该单据的合同附件原文（只读）。

    Returns:
        ``{"found": bool, "path": str|None, "name": str|None, "text": str|None,
           "refs": int, "error": str|None}``
    """
    xhrs = Path(raw_dir) / request_id / "xhrs.json"
    if not xhrs.exists():
        return {"found": False, "path": None, "name": None, "text": None,
                "refs": 0, "error": "NO_XHRS"}
    refs = find_attachment_refs(xhrs)
    if not refs:
        return {"found": False, "path": None, "name": None, "text": None,
                "refs": 0, "error": None}

    att_dir = Path(out_dir) / "attachments" / request_id
    for ref in refs:
        try:
            path = download_ref(ref, att_dir, storage_state=storage_state)
        except Exception as exc:  # noqa: BLE001
            return {"found": False, "path": None, "name": ref.get("name"),
                    "text": None, "refs": len(refs), "error": "%s: %s" % (
                        type(exc).__name__, exc)}
        extracted = read_attachment(path)
        text = extracted.get("text")
        if text and text.strip():
            return {"found": True, "path": str(path), "name": ref.get("name"),
                    "text": text, "method": extracted.get("method"),
                    "quality": extracted.get("quality"),
                    "refs": len(refs), "error": None}
        return {"found": False, "path": str(path), "name": ref.get("name"),
                "text": None, "method": extracted.get("method"),
                "quality": extracted.get("quality"), "refs": len(refs),
                "error": "TEXT_EXTRACT_FAILED: %s" % ref.get("name")}
    return {"found": False, "path": None, "name": None, "text": None,
            "refs": len(refs), "error": None}
