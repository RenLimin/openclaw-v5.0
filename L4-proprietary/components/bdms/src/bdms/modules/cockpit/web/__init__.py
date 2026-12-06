"""驾驶舱 cockpit Web 子应用（独立挂载，M4）。

刻意不改动 bdms/web/main.py：本子应用可用 create_app() 单独 uvicorn 启动，
或在需要时由主应用 app.mount("/cockpit", create_app()) 纳入（接线由 owner
决定，不与并行会话的 main.py 在途改动冲突）。
"""
from .app import create_app  # noqa: F401
