"""
Search module: hybrid keyword + vector search
"""
import numpy as np
from typing import List, Dict, Optional, Tuple
from .db import ProductKBDB

# get_embedding will be injected at runtime
get_embedding = None


class HybridSearch:
    def __init__(self, db: ProductKBDB, embedding_func=None):
        self.db = db
        global get_embedding
        if embedding_func:
            get_embedding = embedding_func

    @staticmethod
    def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        dot_product = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        return dot_product / (norm_a * norm_b)

    def _vector_bruteforce(self, query_embed: np.ndarray, limit: int = 20) -> List[Dict]:
        """FTS 召回为空时，全量向量 cosine 直查（numpy 矩阵化，18562×768 毫秒级）。"""
        import sqlite3
        rows = self.db.execute(
            "SELECT id, embedding, doc_id, chunk_index, title, text FROM doc_chunk "
            "WHERE embedding IS NOT NULL").fetchall()
        if not rows:
            return []
        ids = np.array([r[0] for r in rows])
        mats = np.vstack([np.frombuffer(r[1], dtype=np.float64) for r in rows])
        qn = np.linalg.norm(query_embed)
        if qn == 0:
            return []
        sims = mats @ query_embed / (np.linalg.norm(mats, axis=1) * qn)
        order = np.argsort(sims)[::-1][:limit]
        out = []
        for i in order:
            r = rows[int(i)]
            out.append({
                "chunk_id": int(r[0]),
                "similarity": float(sims[int(i)]),
                "chunk": {"id": r[0], "doc_id": r[2], "chunk_index": r[3],
                          "title": r[4], "text": r[5], "embedding": r[1]}
            })
        return out

    def search(self, query: str, top_k: int = 5) -> List[Dict]:
        """Hybrid search: FTS + vector search"""
        # Get FTS results
        fts_chunk_ids = self.db.fts_search_chunks(query, 20)

        if not get_embedding:
            raise RuntimeError('get_embedding function not injected')

        # Get vector embedding for query
        query_embed = np.array(get_embedding(query))

        # FTS 中文短词（<3字 trigram/unicode61 匹配失败）空召回时，全量向量直查兜底
        if not fts_chunk_ids:
            candidates = self._vector_bruteforce(query_embed, top_k * 4)
            if candidates:
                results = []
                for cand in candidates[:top_k]:
                    chunk = cand["chunk"]
                    doc = self.db.get_doc(chunk["doc_id"])
                    product = self.db.get_product(doc["product_id"])
                    results.append({
                        "product": dict(product),
                        "doc": dict(doc),
                        "chunk": dict(chunk),
                        "similarity": cand["similarity"]
                    })
                return results

        # Collect all candidate chunks
        candidates = []
        seen = set()
        # Process vector candidates first, then FTS
        # For each candidate, get embedding and compute similarity
        for chunk_id in fts_chunk_ids:
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            chunk = self.db.get_chunk(chunk_id)
            if not chunk:
                continue
            if chunk["embedding"] is None:
                continue
            chunk_embed = np.frombuffer(chunk["embedding"], dtype=np.float64)
            similarity = self.cosine_similarity(query_embed, chunk_embed)
            candidates.append({
                "chunk_id": chunk_id,
                "similarity": similarity,
                "chunk": chunk
            })

        # Sort by similarity descending
        candidates.sort(key=lambda x: x["similarity"], reverse=True)

        # Get full info for top results
        results = []
        for cand in candidates[:top_k]:
            chunk = cand["chunk"]
            doc = self.db.get_doc(chunk["doc_id"])
            product = self.db.get_product(doc["product_id"])
            results.append({
                "product": dict(product),
                "doc": dict(doc),
                "chunk": dict(chunk),
                "similarity": cand["similarity"]
            })

        return results
