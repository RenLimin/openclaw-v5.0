"""
数据库初始化与会话管理
"""

from pathlib import Path
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from .models import Base

# 默认数据库路径：组件 data/db/cissp_trainer.db
DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "db" / "cissp_trainer.db"

_engine = None
_SessionLocal = None


def get_engine(db_path: str | Path | None = None):
    """获取数据库 engine（默认路径懒加载单例；显式路径一律新建）。

    显式传入 db_path 时不再命中全局缓存：各测试用 tmp_path 建独立库，
    否则后建的 engine 会覆盖 _engine/_SessionLocal，前一个测试的 session
    就被绑到别的库上，造成「单跑过、全量挂」的状态污染。
    """
    global _engine, _SessionLocal
    path = Path(db_path) if db_path else DEFAULT_DB_PATH
    path_key = str(path.resolve())

    # 仅默认库走单例复用；显式路径每次都给独立 engine/sessionmaker
    if db_path is None and _engine is not None and _engine.url.database == path_key:
        return _engine

    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{path_key}"
    engine = create_engine(url, echo=False, future=True,
                           connect_args={"check_same_thread": False})
    session_local = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)
    if db_path is None:
        _engine = engine
        _SessionLocal = session_local
    return engine


def get_session(db_path: str | Path | None = None) -> Session:
    """获取一个新的数据库 session。

    与 get_engine 同口径：显式路径自建 sessionmaker，避免读到被
    后续 init_db 覆盖的全局 _SessionLocal。
    """
    engine = get_engine(db_path)
    if db_path is None:
        return _SessionLocal()
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)()


@contextmanager
def session_scope(db_path: str | Path | None = None):
    """上下文管理器：自动 commit/rollback/close"""
    session = get_session(db_path)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(db_path: str | Path | None = None, drop_first: bool = False):
    """初始化数据库（建表）"""
    engine = get_engine(db_path)
    if drop_first:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    return engine
