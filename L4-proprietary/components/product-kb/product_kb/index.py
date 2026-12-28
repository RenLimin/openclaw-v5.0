"""
Indexing module: document chunking, embedding generation
"""
import os
import re
import math
import numpy as np
from typing import List, Dict, Optional, Tuple
from .db import ProductKBDB
from .io import TextExtractor

# get_embedding 运行时注入位（build-index 路径此前缺失，导致 NameError 静默降级）。
# 调用方（cli.py cmd_build_index）显式 set_embedding()；未注入时 process_document 直接失败，
# 不再静默写空向量（防止 768/1536 混维污染 1536 库）。
get_embedding = None
EXPECTED_EMBED_DIM: Optional[int] = None  # 首次成功注入后锁定维度，异维一律拒绝


def set_embedding(embed_fn, expected_dim: Optional[int] = None):
    global get_embedding, EXPECTED_EMBED_DIM
    get_embedding = embed_fn
    if expected_dim is not None:
        EXPECTED_EMBED_DIM = expected_dim


class DocumentChunker:
    def __init__(self, min_chunk_size: int = 300, max_chunk_size: int = 1000):
        self.min_chunk_size = min_chunk_size
        self.max_chunk_size = max_chunk_size

    def chunk_text(self, text: str, doc_title: str = None) -> List[Tuple[Optional[str], str]]:
        """Split text into chunks by heading, keep chunk size within range"""
        # Split by heading patterns
        # Heading: starts with #, or 数字.  or 一、二、 etc.
        heading_pattern = re.compile(r'^(?:#+\s+|[\d\.]+\s+|[\u4e00-\u9fa5]{1,2}、)', re.MULTILINE)
        splits = heading_pattern.split(text)
        chunks = []

        current_chunk = []
        current_size = 0
        current_title = doc_title

        for part in splits:
            if not part.strip():
                continue
            lines = part.split('\n')
            for line in lines:
                line = line.rstrip()
                if not line.strip():
                    continue
                line_len = len(line)
                if current_size + line_len > self.max_chunk_size and current_size >= self.min_chunk_size:
                    # Flush current chunk
                    chunks.append((current_title, '\n'.join(current_chunk)))
                    current_chunk = [line]
                    current_size = line_len
                else:
                    current_chunk.append(line)
                    current_size += line_len
            # Check if this is a new heading
            if heading_pattern.match(part):
                # New heading, flush current
                if current_chunk:
                    chunks.append((current_title, '\n'.join(current_chunk)))
                current_title = part.strip()
                current_chunk = []
                current_size = 0

        # Flush remaining
        if current_chunk:
            chunks.append((current_title, '\n'.join(current_chunk)))

        # Merge small chunks
        merged = []
        merged_current = []
        merged_size = 0
        merged_title = None
        for title, chunk in chunks:
            chunk_len = len(chunk)
            if merged_size + chunk_len < self.min_chunk_size and merged_current:
                merged_current.append(chunk)
                merged_size += chunk_len
                if not merged_title:
                    merged_title = title
            else:
                if merged_current:
                    merged.append((merged_title or title, '\n'.join(merged_current)))
                merged_current = [chunk]
                merged_size = chunk_len
                merged_title = title
        if merged_current:
            merged.append((merged_title, '\n'.join(merged_current)))

        return merged

    def process_document(self, db: ProductKBDB, doc_id: int, text: str, doc_title: str = None):
        """Chunk document and store chunks with embeddings"""
        # Delete old chunks
        db.delete_doc_chunks(doc_id)

        if get_embedding is None:
            raise RuntimeError(
                "get_embedding 未注入：请通过 cli.py build-index 的 embedder 通道（--embedder / "
                "OPENAI_EMBEDDING_* env / openclaw.memory_search）注入，勿直接调用本方法。"
            )
        chunks = self.chunk_text(text, doc_title)
        for i, (title, chunk_text) in enumerate(chunks):
            embed_vec = get_embedding(chunk_text)
            # 统一 float64 落盘（search.py / rebuild_embeddings.py 均以 float64 读取）；
            # 历史上曾误用 float32 导致 768 维 blob 被读成 384 维，故同时校验字节长度。
            vec = np.asarray(embed_vec, dtype=np.float64)
            if EXPECTED_EMBED_DIM is not None and (
                vec.ndim != 1 or vec.shape[0] != EXPECTED_EMBED_DIM
                or len(vec.tobytes()) != EXPECTED_EMBED_DIM * 8
            ):
                raise RuntimeError(
                    f"embedding 维度 {vec.shape[0]} != 期望 {EXPECTED_EMBED_DIM} 或字节长度异常，"
                    "拒绝写入防混维/混精度污染"
                )
            embedding = vec.tobytes()
            db.create_doc_chunk(doc_id, i, title, chunk_text, embedding)
