"""
Generic Database operations for Enterprise AI Knowledge Base
L2 infrastructure component, generic for any domain KB
"""
import sqlite3
import re
import datetime
from typing import Optional, List, Dict, Any, Tuple


class AIKB:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = None

    def connect(self):
        # check_same_thread=False: FastAPI async endpoints may run on
        # different threads than the connection creator (event loop vs threadpool)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        if self.conn:
            self.conn.close()

    def init_db(self):
        """Initialize database tables for generic AI KB"""
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()

        # Domain: 顶级域 (产品、合同、文档等不同知识库实例)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS domain (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT UNIQUE NOT NULL,
            description TEXT,
            created_at DATETIME,
            updated_at DATETIME
        )
        """)

        # Collection: 域内分类 (产品线、合同分类、文档分类)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS collection (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            parent_id INTEGER,
            created_at DATETIME,
            updated_at DATETIME,
            FOREIGN KEY (domain_id) REFERENCES domain (id),
            FOREIGN KEY (parent_id) REFERENCES collection (id)
        )
        """)

        # Entity: 实体 (产品、合同、文档)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS entity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id INTEGER NOT NULL,
            collection_id INTEGER,
            entity_type TEXT NOT NULL,
            family TEXT,
            name TEXT NOT NULL,
            aliases TEXT,
            code TEXT,
            version_latest TEXT,
            status TEXT,
            summary TEXT,
            metadata TEXT,
            created_at DATETIME,
            updated_at DATETIME,
            FOREIGN KEY (domain_id) REFERENCES domain (id),
            FOREIGN KEY (collection_id) REFERENCES collection (id),
            UNIQUE (domain_id, entity_type, code)
        )
        """)

        # Attribute: 结构化属性 (SKU、价格等，通用键值对存储)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS entity_attr (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_id INTEGER NOT NULL,
            attr_key TEXT NOT NULL,
            attr_value TEXT,
            attr_type TEXT,
            created_at DATETIME,
            updated_at DATETIME,
            FOREIGN KEY (entity_id) REFERENCES entity (id)
        )
        """)

        # Document asset: 文档资产，关联到实体
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS doc_asset (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_id INTEGER NOT NULL,
            doc_type TEXT NOT NULL,
            original_path TEXT NOT NULL,
            relative_path TEXT,
            file_name TEXT NOT NULL,
            version TEXT,
            format TEXT NOT NULL,
            md5 TEXT,
            permissions TEXT,
            created_at DATETIME,
            updated_at DATETIME,
            FOREIGN KEY (entity_id) REFERENCES entity (id)
        )
        """)

        # Document chunk: 文档切片，存储文本+向量
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS doc_chunk (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            title TEXT,
            text TEXT NOT NULL,
            embedding BLOB,
            permissions TEXT,
            created_at DATETIME,
            updated_at DATETIME,
            FOREIGN KEY (doc_id) REFERENCES doc_asset (id)
        )
        """)

        # Knowledge relation: 知识图谱关系，任意实体间关联
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS kb_relation (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_type TEXT NOT NULL,
            subject_id INTEGER NOT NULL,
            relation_type TEXT NOT NULL,
            object_type TEXT NOT NULL,
            object_id INTEGER NOT NULL,
            metadata TEXT,
            permissions TEXT,
            created_at DATETIME
        )
        """)

        # Knowledge feedback: 用户对查询/答案的有效性反馈
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS kb_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query_text TEXT NOT NULL,
            answer_text TEXT,
            feedback_type TEXT NOT NULL, -- useful / not_useful / incorrect
            feedback_comment TEXT,
            entity_id INTEGER, -- 关联到相关实体 (可选)
            doc_id INTEGER, -- 关联到相关文档 (可选)
            chunk_id INTEGER, -- 关联到相关切片 (可选)
            user_id TEXT, -- 反馈人 (可选)
            domain_id INTEGER, -- O6: 反馈所属域（修复 feedback_cluster 漂移）
            created_at DATETIME NOT NULL,
            FOREIGN KEY (entity_id) REFERENCES entity (id),
            FOREIGN KEY (doc_id) REFERENCES doc_asset (id),
            FOREIGN KEY (chunk_id) REFERENCES doc_chunk (id),
            FOREIGN KEY (domain_id) REFERENCES domain (id)
        )
        """)
        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_kb_feedback_domain
        ON kb_feedback (domain_id, feedback_type)
        """)

        # Migration version: track database schema version
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS kb_migration (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at DATETIME NOT NULL
        )
        """)

        # Audit log: all operations are logged
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS kb_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME NOT NULL,
            user_id TEXT,
            operation_type TEXT NOT NULL,
            object_type TEXT,
            object_id INTEGER,
            request_id TEXT,
            risk_level TEXT,
            rule_triggered TEXT,
            action_taken TEXT NOT NULL,
            details TEXT,
            created_at DATETIME NOT NULL
        )
        """)

        # Template: reusable template for new KB instances
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS kb_template (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            version TEXT NOT NULL,
            description TEXT,
            author TEXT,
            category TEXT,
            config_yaml TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """)

        # FTS indexes
        cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS entity_fts USING fts5(name, aliases);
        """)
        cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS chunk_fts USING fts5(text, tokenize='trigram');
        """)

        self.conn.commit()
        cursor.close()

    def get_now(self) -> str:
        return datetime.datetime.now().isoformat()

    def execute(self, sql: str, params: Tuple = ()) -> sqlite3.Cursor:
        if not self.conn:
            self.connect()
        return self.conn.execute(sql, params)

    def commit(self):
        if self.conn:
            self.conn.commit()

    # --- Domain operations ---
    def get_or_create_domain(self, name: str, code: str, description: str = None) -> int:
        cursor = self.execute("SELECT id FROM domain WHERE code = ?", (code,))
        row = cursor.fetchone()
        if row:
            return row[0]

        now = self.get_now()
        cursor = self.execute("""
        INSERT INTO domain (name, code, description, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """, (name, code, description, now, now))
        self.commit()
        return cursor.lastrowid

    # --- Collection operations ---
    def get_or_create_collection(self, domain_id: int, name: str, parent_id: int = None) -> int:
        cursor = self.execute("""
        SELECT id FROM collection WHERE domain_id = ? AND name = ?
        """, (domain_id, name))
        row = cursor.fetchone()
        if row:
            return row[0]

        now = self.get_now()
        cursor = self.execute("""
        INSERT INTO collection (domain_id, name, parent_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """, (domain_id, name, parent_id, now, now))
        self.commit()
        return cursor.lastrowid

    # --- Entity operations ---
    def get_entity_by_name(self, domain_id: int, name: str) -> Optional[sqlite3.Row]:
        cursor = self.execute("""
        SELECT * FROM entity WHERE domain_id = ? AND name = ?
        """, (domain_id, name))
        return cursor.fetchone()

    def create_entity(self, domain_id: int, collection_id: Optional[int], entity_type: str,
                      family: Optional[str], name: str, aliases: Optional[str], code: Optional[str],
                      version_latest: Optional[str], status: Optional[str], summary: Optional[str],
                      metadata: Optional[str] = None) -> int:
        now = self.get_now()
        cursor = self.execute("""
        INSERT INTO entity (domain_id, collection_id, entity_type, family, name, aliases, code,
                            version_latest, status, summary, metadata, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (domain_id, collection_id, entity_type, family, name, aliases, code,
              version_latest, status, summary, metadata, now, now))
        self.commit()

        # Insert into FTS
        cursor.execute("INSERT INTO entity_fts (rowid, name, aliases) VALUES (?, ?, ?)",
                       (cursor.lastrowid, name, aliases or ""))
        self.commit()
        return cursor.lastrowid

    def update_entity(self, entity_id: int, **kwargs):
        if not kwargs:
            return
        kwargs["updated_at"] = self.get_now()
        set_clause = ", ".join([f"{k} = ?" for k in kwargs.keys()])
        values = list(kwargs.values())
        values.append(entity_id)
        sql = f"UPDATE entity SET {set_clause} WHERE id = ?"
        self.execute(sql, values)
        self.commit()

        # Update FTS if name/aliases changed
        if "name" in kwargs or "aliases" in kwargs:
            name = kwargs.get("name", "")
            aliases = kwargs.get("aliases", "")
            self.execute("UPDATE entity_fts SET name = ?, aliases = ? WHERE rowid = ?",
                         (name, aliases or "", entity_id))
            self.commit()

    # --- Entity attribute operations ---
    def set_entity_attr(self, entity_id: int, attr_key: str, attr_value: str, attr_type: str = "text"):
        """Set or update entity attribute"""
        cursor = self.execute("""
        SELECT id FROM entity_attr WHERE entity_id = ? AND attr_key = ?
        """, (entity_id, attr_key))
        row = cursor.fetchone()
        now = self.get_now()
        if row:
            self.execute("""
            UPDATE entity_attr SET attr_value = ?, attr_type = ?, updated_at = ?
            WHERE id = ?
            """, (attr_value, attr_type, now, row[0]))
        else:
            self.execute("""
            INSERT INTO entity_attr (entity_id, attr_key, attr_value, attr_type, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """, (entity_id, attr_key, attr_value, attr_type, now, now))
        self.commit()

    def get_entity_attrs(self, entity_id: int) -> List[sqlite3.Row]:
        cursor = self.execute("SELECT * FROM entity_attr WHERE entity_id = ?", (entity_id,))
        return cursor.fetchall()

    # --- Doc asset operations ---
    def create_doc_asset(self, entity_id: int, doc_type: str, original_path: str,
                         relative_path: Optional[str], file_name: str, version: Optional[str],
                         format_: str, md5: str, permissions: Optional[str] = None) -> int:
        now = self.get_now()
        cursor = self.execute("""
        INSERT INTO doc_asset (entity_id, doc_type, original_path, relative_path,
                              file_name, version, format, md5, permissions, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (entity_id, doc_type, original_path, relative_path, file_name,
              version, format_, md5, permissions, now, now))
        self.commit()
        return cursor.lastrowid

    def get_doc_by_md5(self, md5: str) -> Optional[sqlite3.Row]:
        cursor = self.execute("SELECT * FROM doc_asset WHERE md5 = ?", (md5,))
        return cursor.fetchone()

    def get_doc_by_original_path(self, original_path: str) -> Optional[sqlite3.Row]:
        """Find the doc_asset row for a given source path (used for update semantics)."""
        cursor = self.execute(
            "SELECT * FROM doc_asset WHERE original_path = ? ORDER BY id DESC LIMIT 1",
            (original_path,))
        return cursor.fetchone()

    def update_doc_asset_md5(self, doc_id: int, md5: str) -> None:
        """Refresh the md5 of an existing doc_asset row (content updated in place)."""
        self.execute(
            "UPDATE doc_asset SET md5 = ?, updated_at = ? WHERE id = ?",
            (md5, self.get_now(), doc_id))
        self.commit()

    def get_doc_chunk_count(self, doc_id: int) -> int:
        """Number of chunks currently stored for a doc (idempotency check)."""
        cursor = self.execute("SELECT COUNT(*) FROM doc_chunk WHERE doc_id = ?", (doc_id,))
        row = cursor.fetchone()
        return int(row[0]) if row else 0

    # --- Doc chunk operations ---
    def create_doc_chunk(self, doc_id: int, chunk_index: int, title: Optional[str],
                         text: str, embedding: Optional[bytes], permissions: Optional[str] = None) -> int:
        now = self.get_now()
        cursor = self.execute("""
        INSERT INTO doc_chunk (doc_id, chunk_index, title, text, embedding, permissions, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (doc_id, chunk_index, title, text, embedding, permissions, now, now))

        chunk_id = cursor.lastrowid
        cursor.execute("INSERT INTO chunk_fts (rowid, text) VALUES (?, ?)", (chunk_id, text))
        self.commit()
        return chunk_id

    def delete_doc_chunks(self, doc_id: int):
        """Delete all chunks for a doc (for re-chunking)"""
        cursor = self.execute("SELECT id FROM doc_chunk WHERE doc_id = ?", (doc_id,))
        for row in cursor.fetchall():
            self.execute("DELETE FROM chunk_fts WHERE rowid = ?", (row[0],))
        self.execute("DELETE FROM doc_chunk WHERE doc_id = ?", (doc_id,))
        self.commit()

    # --- Feedback operations ---
    def add_feedback(self, query_text: str, feedback_type: str, answer_text: str = None,
                     feedback_comment: str = None, entity_id: int = None, doc_id: int = None,
                     chunk_id: int = None, user_id: str = None,
                     domain_id: int = None) -> int:
        """Add user feedback for a query/answer.

        O6: domain_id 记录反馈所属域（feedback_cluster/report 按域归集）。
        """
        now = self.get_now()
        cursor = self.execute("""
        INSERT INTO kb_feedback (query_text, answer_text, feedback_type, feedback_comment,
                               entity_id, doc_id, chunk_id, user_id, domain_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (query_text, answer_text, feedback_type, feedback_comment,
              entity_id, doc_id, chunk_id, user_id, domain_id, now))
        self.commit()
        return cursor.lastrowid

    def get_feedback_stats_for_entity(self, entity_id: int) -> Dict[str, int]:
        """Get feedback statistics for an entity"""
        cursor = self.execute("""
        SELECT feedback_type, COUNT(*) FROM kb_feedback WHERE entity_id = ? GROUP BY feedback_type
        """, (entity_id,))
        stats = {}
        for row in cursor.fetchall():
            stats[row[0]] = row[1]
        return stats

    def get_feedback_stats_for_doc(self, doc_id: int) -> Dict[str, int]:
        """Get feedback statistics for a document"""
        cursor = self.execute("""
        SELECT feedback_type, COUNT(*) FROM kb_feedback WHERE doc_id = ? GROUP BY feedback_type
        """, (doc_id,))
        stats = {}
        for row in cursor.fetchall():
            stats[row[0]] = row[1]
        return stats

    def list_low_score_knowledge(self, domain_id: int, threshold: int = 1) -> List[sqlite3.Row]:
        """List entities that have more than threshold negative feedback"""
        cursor = self.execute("""
        SELECT e.id, e.name, e.domain_id, 
               COUNT(CASE WHEN f.feedback_type IN ('not_useful', 'incorrect') THEN 1 END) as negative_count,
               COUNT(*) as total_count
        FROM entity e
        LEFT JOIN kb_feedback f ON e.id = f.entity_id
        WHERE e.domain_id = ?
        GROUP BY e.id
        HAVING negative_count >= ?
        ORDER BY negative_count DESC
        """, (domain_id, threshold))
        return cursor.fetchall()

    # --- Helper sanitize for FTS ---
    @staticmethod
    def _sanitize_fts_query(query: str) -> str:
        """Sanitize a user query for FTS5 MATCH: strip special chars and quote terms."""
        q = re.sub(r'["\'()\[\]{}*?:^#-]', ' ', query)
        q = re.sub(r'\s+', ' ', q).strip()
        if not q:
            return '""'
        return '"' + q.replace('"', ' ') + '"'

    # --- Query operations ---
    def fts_search_entities(self, domain_id: int, query: str, limit: int = 20, include_expired: bool = False) -> List[int]:
        """FTS search entities by name/aliases, return entity ids"""
        clean = self._sanitize_fts_query(query)
        # Join with domain filter to get only current domain results.
        # Note: FTS5 MATCH cannot be used inside a subquery (rowid IN (...)),
        # so we use a JOIN instead.
        extra_where = "" if include_expired else "AND (e.status IS NULL OR e.status != 'expired')"
        sql = f"""
        SELECT e.id FROM entity_fts f
        JOIN entity e ON e.id = f.rowid
        WHERE (f.name MATCH ? OR f.aliases MATCH ?)
        AND e.domain_id = ? {extra_where}
        LIMIT ?
        """
        try:
            cursor = self.conn.execute(sql, (clean, clean, domain_id, limit))
            return [row[0] for row in cursor.fetchall()]
        except sqlite3.OperationalError:
            # Fallback: try name-only match (some FTS5 setups reject OR on MATCH)
            sql2 = f"""
            SELECT e.id FROM entity_fts f
            JOIN entity e ON e.id = f.rowid
            WHERE f.name MATCH ?
            AND e.domain_id = ? {extra_where}
            LIMIT ?
            """
            try:
                cursor = self.conn.execute(sql2, (clean, domain_id, limit))
                return [row[0] for row in cursor.fetchall()]
            except sqlite3.OperationalError:
                return []

    def fts_search_chunks(self, query: str, limit: int = 20) -> List[int]:
        """FTS search chunks by text, return chunk ids"""
        clean = self._sanitize_fts_query(query)
        cursor = self.conn.execute("""
        SELECT rowid FROM chunk_fts WHERE text MATCH ? LIMIT ?
        """, (clean, limit))
        return [row[0] for row in cursor.fetchall()]

    def find_entities_by_name(self, domain_id: int, name: str, limit: int = 20, include_expired: bool = False) -> List[sqlite3.Row]:
        """Find entities by exact or fuzzy name match, returns entity rows."""
        extra_where = "" if include_expired else "AND (status IS NULL OR status != 'expired')"
        sql = f"""
        SELECT * FROM entity
        WHERE domain_id = ? AND (name = ? OR name LIKE ? OR aliases LIKE ?) {extra_where}
        LIMIT ?
        """
        cursor = self.conn.execute(sql, (domain_id, name, '%' + name + '%', '%' + name + '%', limit))
        return cursor.fetchall()

    def get_docs_by_entity(self, entity_id: int) -> List[sqlite3.Row]:
        """Get all doc_asset rows for an entity."""
        cursor = self.conn.execute("""
        SELECT * FROM doc_asset WHERE entity_id = ? ORDER BY doc_type
        """, (entity_id,))
        return cursor.fetchall()

    def get_chunks_by_doc(self, doc_id: int, limit: int = 10) -> List[sqlite3.Row]:
        """Get first N chunks of a document."""
        cursor = self.conn.execute("""
        SELECT * FROM doc_chunk WHERE doc_id = ? ORDER BY chunk_index LIMIT ?
        """, (doc_id, limit))
        return cursor.fetchall()

    def get_docs_by_relation(self, entity_id: int, relation_type: str = "documents") -> List[sqlite3.Row]:
        """Get doc_asset rows linked to an entity via kb_relation (catalog links)."""
        cursor = self.conn.execute("""
        SELECT da.* FROM kb_relation kr
        INNER JOIN doc_asset da ON kr.object_id = da.id
        WHERE kr.subject_type = 'entity' AND kr.subject_id = ?
          AND kr.relation_type = ? AND kr.object_type = 'doc_asset'
        ORDER BY da.file_name
        """, (entity_id, relation_type))
        return cursor.fetchall()

    def get_entity_knowledge(self, domain_id: int, name: str, chunk_limit: int = 3, include_expired: bool = False) -> List[Dict]:
        """Deterministic knowledge lookup: entity → docs → chunks.
        Falls back to same-family entities' docs when the entity has no docs.
        Returns list of dicts with entity/doc/chunk info."""
        entities = self.find_entities_by_name(domain_id, name, limit=3, include_expired=include_expired)
        results = []
        if not entities:
            # 名字没直接命中：尝试 fuzzy 前缀
            entities = self.find_entities_by_name(domain_id, name[:max(1, len(name) - 3)], limit=3, include_expired=include_expired)
        for ent in entities:
            docs = self.get_docs_by_entity(ent['id'])
            if not docs and ent['family']:
                # 同族回退：找同族其他有文档的实体
                fam_rows = self.execute(
                    "SELECT * FROM entity WHERE domain_id = ? AND family = ? ORDER BY id", (domain_id, ent['family'])
                ).fetchall()
                for fr in fam_rows:
                    if fr['id'] == ent['id']:
                        continue
                    # Skip expired in fallback
                    if not include_expired and fr['status'] == 'expired':
                        continue
                    docs = self.get_docs_by_entity(fr['id'])
                    if docs:
                        break
            for d in docs[:2]:  # 每个实体最多取 2 个文档
                chunks = self.get_chunks_by_doc(d['id'], chunk_limit)
                for c in chunks:
                    results.append({
                        'entity': dict(ent),
                        'doc': dict(d),
                        'chunk': dict(c),
                        'similarity': None,
                    })
                if len(results) >= chunk_limit * 2:
                    break
            if results:
                break
        if not results:
            # FTS 关键词回退：清洗名称后分段尝试匹配
            import re as _re
            clean = _re.sub(r'[Vv][0-9.]+|（.*?）|\(.*?\)|[0-9.]+', '', name).strip()
            candidates = []
            if clean:
                candidates.append(clean)
                candidates.append(clean[:6])
                candidates.append(clean[:4])
            seen_docs = set()
            for kw in candidates:
                if not kw or len(kw) < 3:
                    continue
                try:
                    cursor = self.conn.execute(
                        "SELECT rowid FROM chunk_fts WHERE text MATCH ? LIMIT 6", (kw,)
                    )
                except sqlite3.OperationalError:
                    continue
                for (chunk_id,) in cursor.fetchall():
                    chunk = self.get_chunk(chunk_id)
                    if not chunk:
                        continue
                    if chunk['doc_id'] in seen_docs:
                        continue
                    seen_docs.add(chunk['doc_id'])
                    d = self.get_doc(chunk['doc_id'])
                    if d is None:
                        continue
                    ent_row = self.get_entity(d['entity_id'])
                    if ent_row is None:
                        continue
                    # Skip expired entities in FTS fallback
                    if not include_expired and ent_row['status'] == 'expired':
                        continue
                    results.append({
                        'entity': dict(ent_row) if ent_row else {'name': '未知'},
                        'doc': dict(d),
                        'chunk': dict(chunk),
                        'similarity': None,
                    })
                    if len(results) >= chunk_limit * 2:
                        return results
        return results

    def get_entity(self, entity_id: int) -> Optional[sqlite3.Row]:
        cursor = self.execute("SELECT * FROM entity WHERE id = ?", (entity_id,))
        return cursor.fetchone()

    def get_chunk(self, chunk_id: int) -> Optional[sqlite3.Row]:
        cursor = self.execute("SELECT * FROM doc_chunk WHERE id = ?", (chunk_id,))
        return cursor.fetchone()

    def get_doc(self, doc_id: int) -> Optional[sqlite3.Row]:
        cursor = self.execute("SELECT * FROM doc_asset WHERE id = ?", (doc_id,))
        return cursor.fetchone()

    def list_entities_by_collection(self, collection_id: int, status: str = None) -> List[sqlite3.Row]:
        if status:
            cursor = self.execute("""
            SELECT * FROM entity WHERE collection_id = ? AND status = ?
            """, (collection_id, status))
        else:
            cursor = self.execute("""
            SELECT * FROM entity WHERE collection_id = ? AND (status IS NULL OR status != 'expired')
            """, (collection_id,))
        return cursor.fetchall()

    def count_entities(self, domain_id: int = None, include_expired: bool = False) -> int:
        if include_expired:
            if domain_id:
                cursor = self.execute("SELECT COUNT(*) FROM entity WHERE domain_id = ?", (domain_id,))
            else:
                cursor = self.execute("SELECT COUNT(*) FROM entity")
        else:
            if domain_id:
                cursor = self.execute("""
                SELECT COUNT(*) FROM entity WHERE domain_id = ? AND (status IS NULL OR status != 'expired')
                """, (domain_id,))
            else:
                cursor = self.execute("""
                SELECT COUNT(*) FROM entity WHERE status IS NULL OR status != 'expired'
                """)
        return cursor.fetchone()[0]

    def count_docs(self, domain_id: int = None) -> int:
        if domain_id:
            cursor = self.execute("""
            SELECT COUNT(*) FROM doc_asset da
            JOIN entity e ON da.entity_id = e.id WHERE e.domain_id = ? AND (e.status IS NULL OR e.status != 'expired')
            """, (domain_id,))
        else:
            cursor = self.execute("""
            SELECT COUNT(*) FROM doc_asset da
            JOIN entity e ON da.entity_id = e.id WHERE (e.status IS NULL OR e.status != 'expired')
            """)
        return cursor.fetchone()[0]

    def count_chunks(self, domain_id: int = None) -> int:
        if domain_id:
            cursor = self.execute("""
            SELECT COUNT(*) FROM doc_chunk dc
            JOIN doc_asset da ON dc.doc_id = da.id
            JOIN entity e ON da.entity_id = e.id WHERE e.domain_id = ? AND (e.status IS NULL OR e.status != 'expired')
            """, (domain_id,))
        else:
            cursor = self.execute("""
            SELECT COUNT(*) FROM doc_chunk dc
            JOIN doc_asset da ON dc.doc_id = da.id
            JOIN entity e ON da.entity_id = e.id WHERE (e.status IS NULL OR e.status != 'expired')
            """)
        return cursor.fetchone()[0]

    def get_all_domains(self) -> List[sqlite3.Row]:
        cursor = self.execute("SELECT * FROM domain ORDER BY name")
        return cursor.fetchall()

    # --- Operational ontology: P1 identity layer (migration v8) ---
    def init_ontology_identity_tables(self):
        """Create ont_identity / ont_identity_alias tables and register migration v8.

        Incremental only: existing tables and read paths are untouched.
        Idempotent: safe to call on an already migrated database.
        """
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()

        # 权威身份（详设 §2.1）
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_identity (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id        INTEGER NOT NULL REFERENCES domain(id),
            object_type      TEXT NOT NULL,
            canonical_key    TEXT NOT NULL,
            system_of_record TEXT NOT NULL,
            display_name     TEXT,
            status           TEXT DEFAULT 'active',
            merged_into      INTEGER REFERENCES ont_identity(id),
            metadata         TEXT,
            created_at       DATETIME NOT NULL,
            updated_at       DATETIME NOT NULL,
            UNIQUE (domain_id, object_type, canonical_key)
        )
        """)
        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_ont_identity_sor
        ON ont_identity(system_of_record)
        """)

        # 跨源别名（详设 §2.1）
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_identity_alias (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            identity_id   INTEGER NOT NULL REFERENCES ont_identity(id),
            source_system TEXT NOT NULL,
            source_key    TEXT NOT NULL,
            confidence    REAL,
            created_at    DATETIME NOT NULL,
            UNIQUE (source_system, source_key)
        )
        """)

        self.conn.commit()
        cursor.close()

        # 登记 migration v8（幂等：已登记则跳过）
        if self.get_current_migration_version() < 8:
            self.apply_migration(8, "operational_ontology_identity")

    # --- Operational ontology: P2 kinetic layer (migration v9) ---
    def init_ontology_kinetic_tables(self):
        """Create ont_action_type / ont_function_def tables and register migration v9.

        Incremental only: existing tables and read paths are untouched.
        Idempotent: safe to call on an already migrated database.
        DDL per DESIGN-DETAIL-operational-ontology-v1.0 §2.2.
        """
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()

        # 动作类型（结构通道，装配期注册）
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_action_type (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id         INTEGER NOT NULL REFERENCES domain(id),
            name              TEXT NOT NULL,
            object_type       TEXT NOT NULL,
            params_schema     TEXT NOT NULL,
            precondition      TEXT,
            required_approval TEXT NOT NULL DEFAULT 'none',
            writeback_target  TEXT,
            version           INTEGER DEFAULT 1,
            status            TEXT DEFAULT 'active',
            created_at        DATETIME NOT NULL,
            updated_at        DATETIME NOT NULL,
            UNIQUE (domain_id, name, version)
        )
        """)

        # 函数定义（handler_ref 由 L3/L4 装配期注入，L2 惰性加载）
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_function_def (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id     INTEGER NOT NULL REFERENCES domain(id),
            name          TEXT NOT NULL,
            kind          TEXT NOT NULL,
            handler_ref   TEXT NOT NULL,
            io_schema     TEXT,
            deterministic INTEGER DEFAULT 1,
            version       INTEGER DEFAULT 1,
            status        TEXT DEFAULT 'active',
            created_at    DATETIME NOT NULL,
            updated_at    DATETIME NOT NULL,
            UNIQUE (domain_id, name, version)
        )
        """)

        self.conn.commit()
        cursor.close()

        # 登记 migration v9（幂等：已登记则跳过）
        if self.get_current_migration_version() < 9:
            self.apply_migration(9, "operational_ontology_kinetic")

    # --- Operational ontology: P3 proposal gate (migration v10) ---
    def init_ontology_proposal_tables(self):
        """Create ont_proposal / ont_decision_record tables, register v10.

        Incremental only: existing tables and read paths are untouched.
        Idempotent: safe on an already migrated database.
        DDL strictly per DESIGN-DETAIL-operational-ontology-v1.0 §2.3.
        """
        if not self.conn:
            self.connect()

        cursor = self.conn.cursor()

        # 写治理提案：五态状态机（pending|validated|rejected|committed|failed）
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_proposal (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id         INTEGER NOT NULL REFERENCES domain(id),
            action_type_id    INTEGER NOT NULL REFERENCES ont_action_type(id),
            caller_id         TEXT NOT NULL,
            caller_kind       TEXT NOT NULL,
            params            TEXT NOT NULL,
            target_snapshot   TEXT NOT NULL,
            status            TEXT NOT NULL DEFAULT 'pending',
            validation_result TEXT,
            review_by         TEXT,
            review_at         DATETIME,
            idempotency_key   TEXT UNIQUE,
            created_at        DATETIME NOT NULL,
            committed_at      DATETIME
        )
        """)
        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_ont_proposal_status
        ON ont_proposal(status)
        """)

        # 决策对象：commit / 人工直录 / 归并均留痕
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_decision_record (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            proposal_id INTEGER REFERENCES ont_proposal(id),
            domain_id   INTEGER NOT NULL REFERENCES domain(id),
            action_type TEXT NOT NULL,
            object_refs TEXT NOT NULL,
            actor_id    TEXT NOT NULL,
            actor_kind  TEXT NOT NULL,
            rationale   TEXT,
            change_set  TEXT NOT NULL,
            evidence    TEXT,
            result      TEXT NOT NULL,
            token_fingerprint TEXT,
            ts          DATETIME NOT NULL
        )
        """)
        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_ont_decision_ts
        ON ont_decision_record(ts)
        """)

        # P8.1 B1: exact-action binding column (additive; legacy rows NULL).
        # Ensured here so any caller that builds ont_proposal has the column,
        # regardless of whether the v15 evidence tables are initialised.
        pcols = [r[1] for r in cursor.execute("PRAGMA table_info(ont_proposal)")]
        if "content_hash" not in pcols:
            cursor.execute(
                "ALTER TABLE ont_proposal ADD COLUMN content_hash TEXT"
            )
            self.conn.commit()

        # P8.1 evidence tables are part of the commit path: effect evidence
        # and the tamper-evident chain must exist wherever commits can run.
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_writeback_effect (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            proposal_id      INTEGER NOT NULL REFERENCES ont_proposal(id),
            step_seq         INTEGER NOT NULL DEFAULT 0,
            connector_key    TEXT,
            outcome          TEXT NOT NULL,
            receiver_receipt TEXT,
            readback_payload TEXT,
            readback_matched INTEGER,
            canary           INTEGER NOT NULL DEFAULT 0,
            ts               TEXT NOT NULL
        )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_ont_wbeffect_proposal "
            "ON ont_writeback_effect(proposal_id)"
        )
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_audit_chain (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            seq            INTEGER NOT NULL UNIQUE,
            prev_hash      TEXT NOT NULL,
            payload_hash   TEXT NOT NULL,
            policy_version TEXT NOT NULL,
            decision       TEXT NOT NULL,
            result         TEXT,
            reason         TEXT,
            actor_kind     TEXT,
            extra          TEXT,
            ts             TEXT NOT NULL
        )
        """)
        self.conn.commit()

        # 登记 migration v10（幂等：已登记则跳过）
        if self.get_current_migration_version() < 10:
            self.apply_migration(10, "operational_ontology_proposal")

    # --- Operational ontology: P4 saga writeback steps (migration v11) ---
    def init_ontology_saga_tables(self):
        """Create ont_writeback_step table, register v11.

        P4: an action may bind MULTIPLE ordered writeback targets.
        Independent table (does not alter ont_action_type); each row is one
        ordered step (connector_key resolved from ProposalService.connectors).
        Single-target actions keep using ont_action_type.writeback_target.
        """
        if not self.conn:
            self.connect()
        cursor = self.conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_writeback_step (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            action_type_id INTEGER NOT NULL REFERENCES ont_action_type(id),
            seq            INTEGER NOT NULL,
            connector_key  TEXT NOT NULL,
            payload_schema TEXT,
            created_at     DATETIME NOT NULL,
            UNIQUE (action_type_id, seq)
        )
        """)
        self.conn.commit()
        cursor.close()
        if self.get_current_migration_version() < 11:
            self.apply_migration(11, "operational_ontology_saga")

    # --- Operational ontology: P6 identity token fingerprint (migration v12) ---
    def init_ontology_identity_token_tables(self):
        """Add ont_decision_record.token_fingerprint column, register v12.

        Incremental ALTER TABLE (idempotent via PRAGMA table_info); legacy rows
        stay NULL (= pre-v12 historical decisions, not backfilled). Stores only
        a non-reversible token fingerprint, never the token plaintext.
        """
        if not self.conn:
            self.connect()
        cursor = self.conn.cursor()
        cols = {r[1] for r in cursor.execute("PRAGMA table_info(ont_decision_record)")}
        if "token_fingerprint" not in cols:
            cursor.execute(
                "ALTER TABLE ont_decision_record "
                "ADD COLUMN token_fingerprint TEXT"
            )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_ont_decision_tokenfp "
            "ON ont_decision_record(token_fingerprint)"
        )
        self.conn.commit()
        cursor.close()
        if self.get_current_migration_version() < 12:
            self.apply_migration(12, "ontology_identity_token_fingerprint")

    # --- Operational ontology: P7 object-level markings (migration v13) ---
    def init_ontology_marking_tables(self):
        """Create ont_marking / ont_marking_grant tables, register v13.

        Object-level (mandatory) security layer. Grants are time-bounded
        (expires_at NOT NULL) to avoid stale grants after role changes.
        No backfill: existing ont_identity rows are untouched, so a legacy
        database behaves exactly as P6 until markings are configured.
        """
        if not self.conn:
            self.connect()
        cursor = self.conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_marking (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id   INTEGER NOT NULL REFERENCES domain(id),
            code        TEXT NOT NULL,
            name        TEXT NOT NULL,
            sensitivity TEXT NOT NULL DEFAULT 'normal',
            owner       TEXT,
            created_at  TEXT NOT NULL,
            UNIQUE(domain_id, code)
        )
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_marking_grant (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            marking_id  INTEGER NOT NULL REFERENCES ont_marking(id),
            subject     TEXT NOT NULL,
            source      TEXT NOT NULL,
            granted_at  TEXT NOT NULL,
            expires_at  TEXT NOT NULL,
            revoked_at  TEXT,
            granted_by  TEXT,
            UNIQUE(marking_id, subject)
        )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_ont_grant_subject "
            "ON ont_marking_grant(subject)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_ont_grant_marking "
            "ON ont_marking_grant(marking_id)"
        )
        self.conn.commit()
        cursor.close()
        if self.get_current_migration_version() < 13:
            self.apply_migration(13, "object_level_markings")

    # --- Operational ontology: P8.0 eval harness (migration v14) ---
    def init_ontology_eval_tables(self):
        """Create ont_eval_suite/case/run/result tables, register v14.

        Eval harness measures whether the governance itself works:
        pass@1/pass@k on the real proposal chain, fault-injection (block)
        cases, trajectory ordering assertions. Pure measurement: eval
        results NEVER authorize or deny anything.
        """
        if not self.conn:
            self.connect()
        cursor = self.conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_eval_suite (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id   TEXT,
            domain_id   INTEGER REFERENCES domain(id),
            created_at  TEXT NOT NULL,
            UNIQUE(name)
        )
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_eval_case (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            suite_id    INTEGER NOT NULL REFERENCES ont_eval_suite(id),
            kind        TEXT NOT NULL,
            input       TEXT NOT NULL,
            expected    TEXT,
            assert_type TEXT NOT NULL,
            weight      REAL NOT NULL DEFAULT 1.0
        )
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_eval_run (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            suite_id    INTEGER NOT NULL REFERENCES ont_eval_suite(id),
            run_at      TEXT NOT NULL,
            pass_count  INTEGER NOT NULL,
            fail_count  INTEGER NOT NULL,
            total       INTEGER NOT NULL,
            pass1       REAL NOT NULL,
            passk       REAL NOT NULL,
            k           INTEGER NOT NULL DEFAULT 1
        )
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ont_eval_result (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id       INTEGER NOT NULL REFERENCES ont_eval_run(id),
            case_id      INTEGER NOT NULL REFERENCES ont_eval_case(id),
            attempt      INTEGER NOT NULL,
            passed       INTEGER NOT NULL,
            decision_code TEXT,
            latency_ms   REAL,
            detail       TEXT
        )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_ont_eval_result_run "
            "ON ont_eval_result(run_id)"
        )
        self.conn.commit()
        cursor.close()
        if self.get_current_migration_version() < 14:
            self.apply_migration(14, "ontology_eval_harness")

    # --- Operational ontology: P8.1 write evidence boundary (migration v15) ---
    def init_ontology_evidence_tables(self):
        """P8.1: content_hash binding, writeback effect evidence, tamper-evident
        audit chain. Additive + idempotent; legacy proposals keep NULL hash.
        """
        # All P8.1 schema (content_hash + ont_writeback_effect +
        # ont_audit_chain) is created by the proposal-table init, the owner of
        # the commit path. Here we only guarantee it exists on a fresh DB and
        # register migration v15.
        self.init_ontology_proposal_tables()
        if self.get_current_migration_version() < 15:
            self.apply_migration(15, "write_evidence_boundary")

    def init_object_candidate_tables(self):
        """business-ontology O2：对象化 staging 表（档案→候选→人确认→正式对象）。

        正式对象落既有 entity/entity_attr；本方法只建候选暂存表。
        additive + idempotent，登记 migration v16。
        """
        if not self.conn:
            self.connect()
        self.execute("""
        CREATE TABLE IF NOT EXISTS obj_candidate (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id INTEGER NOT NULL,
            object_type TEXT NOT NULL,
            object_key TEXT NOT NULL,
            display_name TEXT NOT NULL,
            attrs_json TEXT,
            evidence_json TEXT NOT NULL,
            source_doc_id INTEGER,
            status TEXT NOT NULL DEFAULT 'pending',
            proposer TEXT,
            created_at DATETIME NOT NULL,
            confirmed_at DATETIME,
            confirmed_by TEXT,
            reject_reason TEXT,
            UNIQUE(domain_id, object_type, object_key)
        )
        """)
        self.execute("""
        CREATE INDEX IF NOT EXISTS idx_obj_candidate_status
        ON obj_candidate (domain_id, status)
        """)
        self.commit()
        if self.get_current_migration_version() < 16:
            self.apply_migration(16, "object_candidate_staging")

    def init_link_candidate_tables(self):
        """business-ontology O3：跨域类型化 link 候选暂存表。

        与 O2 obj_candidate 同范式；confirm 后经应用层幂等去重落 kb_relation。
        additive + idempotent，登记 migration v17。
        """
        if not self.conn:
            self.connect()
        self.execute("""
        CREATE TABLE IF NOT EXISTS link_candidate (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_domain_id INTEGER NOT NULL,
            subject_type TEXT NOT NULL,
            subject_key TEXT NOT NULL,
            relation_type TEXT NOT NULL,
            object_domain_id INTEGER NOT NULL,
            object_type TEXT NOT NULL,
            object_key TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            proposer TEXT,
            created_at DATETIME NOT NULL,
            confirmed_at DATETIME,
            confirmed_by TEXT,
            reject_reason TEXT,
            UNIQUE(subject_domain_id, subject_type, subject_key,
                   relation_type, object_domain_id, object_type, object_key)
        )
        """)
        self.execute("""
        CREATE INDEX IF NOT EXISTS idx_link_candidate_status
        ON link_candidate (subject_domain_id, status)
        """)
        self.commit()
        if self.get_current_migration_version() < 17:
            self.apply_migration(17, "link_candidate_staging")

    def init_entity_scoped_identity(self):
        """business-ontology O4.5 (migration v18)：entity 身份从「全局唯一 code」
        收窄为「UNIQUE(domain_id, entity_type, code)」。

        动机：真实权威库里 SKU 与所属 product 共用来源编码（193/385），全局 code
        唯一会让跨类型同码冲突。entity 为 CREATE TABLE IF NOT EXISTS，旧库不会随
        DDL 变更，故用 12 步表重建，**保留原 id**（kb_relation/doc_asset 等按 id
        引用不断）。additive + idempotent，仅在 migration 版本 < 18 时执行。
        """
        if not self.conn:
            self.connect()

        already = self.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='entity'"
        ).fetchone()
        if not already:
            # 全新库会由 init_db 直接按新 DDL 建表（见 entity 定义），此处只登记版本
            if self.get_current_migration_version() < 18:
                self.apply_migration(18, "entity_scoped_identity")
            return

        # 已是目标约束则幂等跳过（检测 sql_create 是否含复合 UNIQUE）
        ddl = self.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='entity'"
        ).fetchone()[0] or ""
        target = "UNIQUE (domain_id, entity_type, code)"
        target_alt = "UNIQUE(domain_id, entity_type, code)"
        if target in ddl or target_alt in ddl:
            if self.get_current_migration_version() < 18:
                self.apply_migration(18, "entity_scoped_identity")
            return

        if self.get_current_migration_version() >= 18:
            # 版本已登记但表结构仍旧 → 异常，不擅自重建
            raise RuntimeError("migration v18 已登记但 entity 仍为全局 code 唯一；需人工介入")

        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN")
            # 冲突预检：新复合键下不允许同 (domain,type,code) 多行（历史脏数据）
            dup = cur.execute(
                "SELECT domain_id, entity_type, code, COUNT(*) n FROM entity "
                "WHERE code IS NOT NULL GROUP BY domain_id, entity_type, code "
                "HAVING n > 1 LIMIT 1"
            ).fetchone()
            if dup:
                raise RuntimeError(
                    f"entity 存在违反新复合键的重复行 domain={dup[0]} type={dup[1]} "
                    f"code={dup[2]} n={dup[3]}；迁移中止"
                )

            before = cur.execute("SELECT COUNT(*) FROM entity").fetchone()[0]
            cur.execute("""
            CREATE TABLE entity_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain_id INTEGER NOT NULL,
                collection_id INTEGER,
                entity_type TEXT NOT NULL,
                family TEXT,
                name TEXT NOT NULL,
                aliases TEXT,
                code TEXT,
                version_latest TEXT,
                status TEXT,
                summary TEXT,
                metadata TEXT,
                created_at DATETIME,
                updated_at DATETIME,
                FOREIGN KEY (domain_id) REFERENCES domain (id),
                FOREIGN KEY (collection_id) REFERENCES collection (id),
                UNIQUE (domain_id, entity_type, code)
            )
            """)
            cur.execute("""
            INSERT INTO entity_new (id, domain_id, collection_id, entity_type, family,
                name, aliases, code, version_latest, status, summary, metadata,
                created_at, updated_at)
            SELECT id, domain_id, collection_id, entity_type, family, name, aliases,
                code, version_latest, status, summary, metadata, created_at, updated_at
            FROM entity
            """)
            after = cur.execute("SELECT COUNT(*) FROM entity_new").fetchone()[0]
            if after != before:
                raise RuntimeError(f"entity 重建行数不一致 {before} -> {after}；回滚")
            cur.execute("DROP TABLE entity")
            cur.execute("ALTER TABLE entity_new RENAME TO entity")
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise

        self.commit()
        self.apply_migration(18, "entity_scoped_identity")

    # --- O6: feedback domain scoping (migration v19) ---
    def init_feedback_domain_column(self):
        """business-ontology O6 (migration v19)：kb_feedback 增 domain_id 列。

        动机：feedback_cluster.get_all_feedback 按 domain_id 过滤，但建表 DDL
        长期缺该列（schema 漂移，一跑即 OperationalError）；O6 反馈回流要按域
        归集。additive + idempotent：旧库 ALTER 增列，新库 DDL 已含列。
        """
        if not self.conn:
            self.connect()
        cols = [r[1] for r in self.execute("PRAGMA table_info(kb_feedback)")]
        if "domain_id" not in cols:
            self.execute(
                "ALTER TABLE kb_feedback ADD COLUMN domain_id INTEGER"
            )
            self.commit()
        self.execute("""
        CREATE INDEX IF NOT EXISTS idx_kb_feedback_domain
        ON kb_feedback (domain_id, feedback_type)
        """)
        self.commit()
        if self.get_current_migration_version() < 19:
            self.apply_migration(19, "feedback_domain_column")

    # --- Operational ontology: one-shot bootstrap for runtime entrypoints ---
    def init_ontology_tables(self):
        """Create ALL ontology tables (v8-v11) in dependency order.

        Idempotent: each sub-init is CREATE IF NOT EXISTS + guarded migration.
        Used by runtime entrypoints (REST / MCP) so that proposal/action/identity/
        saga tables all exist even on a fresh database. Without this, a fresh DB
        only gets proposal tables and propose_action fails with
        'no such table: ont_action_type'.
        """
        self.init_ontology_identity_tables()
        self.init_ontology_kinetic_tables()
        self.init_ontology_proposal_tables()
        self.init_ontology_saga_tables()
        self.init_ontology_identity_token_tables()
        self.init_ontology_marking_tables()
        self.init_ontology_eval_tables()
        self.init_ontology_evidence_tables()
        self.init_object_candidate_tables()
        self.init_link_candidate_tables()
        self.init_entity_scoped_identity()

    # --- Migration ---
    def get_current_migration_version(self) -> int:
        """Get the highest applied migration version"""
        if not self.conn:
            self.connect()
        cursor = self.execute("SELECT MAX(version) FROM kb_migration")
        row = cursor.fetchone()
        return row[0] if row[0] is not None else 0

    def apply_migration(self, version: int, name: str):
        """Record that a migration has been applied"""
        now = self.get_now()
        self.execute("INSERT INTO kb_migration (version, name, applied_at) VALUES (?, ?, ?)",
                     (version, name, now))
        self.commit()

    # --- Audit log ---
    def add_audit_log(self, operation_type: str, user_id: str = None,
                     object_type: str = None, object_id: int = None,
                     request_id: str = None, risk_level: str = None,
                     rule_triggered: str = None, action_taken: str = None,
                     details: str = None) -> int:
        """Add an audit log entry"""
        now = self.get_now()
        cursor = self.execute("""
        INSERT INTO kb_audit_log (
            timestamp, user_id, operation_type, object_type, object_id,
            request_id, risk_level, rule_triggered, action_taken, details, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (now, user_id, operation_type, object_type, object_id,
              request_id, risk_level, rule_triggered, action_taken, details, now))
        self.commit()
        return cursor.lastrowid

    # --- Template storage ---
    def save_template(self, template_id: str, name: str, version: str,
                      description: str, author: str, category: str,
                      config_yaml: str) -> int:
        """Save or update a template"""
        now = self.get_now()
        cursor = self.execute("SELECT id FROM kb_template WHERE template_id = ?", (template_id,))
        row = cursor.fetchone()
        if row:
            self.execute("""
            UPDATE kb_template
            SET name = ?, version = ?, description = ?, author = ?, category = ?,
                config_yaml = ?, updated_at = ?
            WHERE id = ?
            """, (name, version, description, author, category, config_yaml, now, row[0]))
            self.commit()
            return row[0]
        else:
            cursor = self.execute("""
            INSERT INTO kb_template (template_id, name, version, description, author, category,
                                     config_yaml, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (template_id, name, version, description, author, category, config_yaml, now, now))
            self.commit()
            return cursor.lastrowid

