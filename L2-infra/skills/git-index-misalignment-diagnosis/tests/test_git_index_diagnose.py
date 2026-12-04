#!/usr/bin/env python3
"""
三连证诊断器端到端测试 —— 使用 tmp_path 下真实 git 仓库，
覆盖事故 2026-12-02 的核心场景：在子目录里用仓库根相对路径误判。
"""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = (Path(__file__).resolve().parent.parent
          / "scripts" / "git_index_diagnose.py")


def _load_mod():
    spec = importlib.util.spec_from_file_location("gid", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gid"] = mod  # py3.14 dataclass 需要模块已注册
    spec.loader.exec_module(mod)
    return mod


gid = _load_mod()


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=str(repo),
                   capture_output=True, text=True, check=True)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "proj"
    (r / "finance-engine").mkdir(parents=True)
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "t@t.co")
    _git(r, "config", "user.name", "t")
    _git(r, "config", "commit.gpgsign", "false")
    # 关键：finance-engine 整体已入库（模拟事故真相）
    f = r / "finance-engine" / "a.py"
    f.write_text("print('a')\n")
    _git(r, "add", ".")
    _git(r, "commit", "-qm", "initial")
    return r


# ---------- 路径口径：事故核心 ----------

def test_tracked_clean_from_repo_root(repo):
    d = gid.diagnose(["finance-engine"], cwd=repo)
    assert d.exit_code == gid.RC_CLEAN
    v = d.paths[0]
    assert v.status == "clean"
    assert len(v.tracked_files) == 1
    assert v.first_add_commit is not None


def test_false_premise_when_claim_untracked_but_clean(repo):
    """事故场景：声称 finance-engine 未跟踪需补提交，但它早入库 → exit 3"""
    d = gid.diagnose(["finance-engine"], cwd=repo, claim="untracked")
    assert d.exit_code == gid.RC_FALSE_PREMISE
    assert d.overall_status == "false_premise"


def test_subdir_cwd_repo_root_relative_path_resolves(repo):
    """
    事故根因：cwd 在子目录 finance-engine，却传「仓库根相对」路径
    finance-engine。旧做法静默落空；诊断器必须自动校正口径而非误判。
    """
    sub = repo / "finance-engine"
    d = gid.diagnose(["finance-engine"], cwd=sub)
    # 口径 B 兜底：应识别为仓库根下的 finance-engine 且 clean
    assert d.exit_code == gid.RC_CLEAN
    assert d.paths[0].exists_on_disk is True
    assert d.paths[0].status == "clean"


def test_subdir_cwd_native_relative_path(repo):
    """cwd 在子目录，用本地相对路径 '.' 查自身 → clean"""
    sub = repo / "finance-engine"
    d = gid.diagnose(["."], cwd=sub)
    assert d.exit_code == gid.RC_CLEAN


# ---------- 真实变更 ----------

def test_untracked_file_detected(repo):
    (repo / "finance-engine" / "new.py").write_text("x=1\n")
    d = gid.diagnose(["finance-engine"], cwd=repo)
    assert d.exit_code == gid.RC_CHANGES_PRESENT
    assert any("new.py" in u for u in d.paths[0].untracked_files)


def test_uncommitted_modification_detected(repo):
    (repo / "finance-engine" / "a.py").write_text("print('changed')\n")
    d = gid.diagnose(["finance-engine"], cwd=repo)
    assert d.exit_code == gid.RC_CHANGES_PRESENT
    assert d.paths[0].diff_nonempty is True


def test_claim_untracked_valid_when_actually_untracked(repo):
    (repo / "finance-engine" / "new.py").write_text("x\n")
    d = gid.diagnose(["finance-engine"], cwd=repo, claim="untracked")
    # 前提属实 → 不是 false_premise
    assert d.exit_code == gid.RC_CHANGES_PRESENT


# ---------- 错误处理 ----------

def test_nonexistent_path_is_git_error(repo):
    d = gid.diagnose(["does-not-exist"], cwd=repo)
    assert d.exit_code == gid.RC_GIT_ERROR
    assert d.paths[0].exists_on_disk is False


def test_not_a_git_repo(tmp_path):
    d = gid.diagnose(["."], cwd=tmp_path)
    assert d.exit_code == gid.RC_GIT_ERROR
    assert d.repo_root is None


def test_empty_directory(repo):
    (repo / "emptydir").mkdir()
    d = gid.diagnose(["emptydir"], cwd=repo)
    # git 不跟踪空目录 → 报告 changes（提示性），非 false_premise
    assert d.exit_code == gid.RC_CHANGES_PRESENT


def test_multiple_paths_mixed(repo):
    (repo / "finance-engine" / "new.py").write_text("x\n")
    (repo / "other").mkdir()
    d = gid.diagnose(["finance-engine", "other"], cwd=repo)
    assert len(d.paths) == 2
    assert d.exit_code == gid.RC_CHANGES_PRESENT
