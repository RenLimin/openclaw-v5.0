#!/usr/bin/env python3
"""Hard Rule 3：owner 占位还原（此前零覆盖，G-OWN）。"""
import pytest

from summary_lib import resolve_owner, is_placeholder_owner


class TestPlaceholder:
    @pytest.mark.parametrize("name", ["", "管理员", "admin", "系统", "流程自动化", None])
    def test_placeholders(self, name):
        assert is_placeholder_owner(name)

    @pytest.mark.parametrize("name", ["张三", "胡李鑫", " 曲婷婷 "])
    def test_real_person(self, name):
        assert not is_placeholder_owner(name)


class TestResolveOwner:
    def test_real_owner_field_is_verified(self):
        name, ev = resolve_owner("张三")
        assert (name, ev) == ("张三", "已验证")

    def test_placeholder_single_timesheet_approver_is_verified(self):
        # 工时审批唯一人 = 强证据
        name, ev = resolve_owner("管理员", timesheet_approvers=["胡李鑫"])
        assert name == "胡李鑫" and ev == "已验证"

    def test_empty_owner_single_approver(self):
        name, ev = resolve_owner(None, timesheet_approvers=["曲婷婷"])
        assert name == "曲婷婷" and ev == "已验证"

    def test_multiple_approvers_falls_back_to_comment_majority_inferred(self):
        name, ev = resolve_owner(
            "管理员",
            timesheet_approvers=["胡李鑫", "曲婷婷"],          # 不唯一，不强判
            comment_authors=["郭仕娜", "郭仕娜", "冯刚"],       # 郭占多数 -> 推断
        )
        assert name == "郭仕娜" and ev == "推断"

    def test_comment_tie_no_majority_is_missing(self):
        # 评论 2:2 无多数，证据不足 -> 缺失
        name, ev = resolve_owner("管理员", comment_authors=["A", "A", "B", "B"])
        assert name == "【缺失】" and ev == "缺失"

    def test_no_evidence_is_missing(self):
        name, ev = resolve_owner("管理员")
        assert name == "【缺失】" and ev == "缺失"

    def test_placeholder_authors_ignored_in_comments(self):
        name, ev = resolve_owner(
            "管理员", comment_authors=["流程自动化", "管理员", "张三", "张三"]
        )
        assert name == "张三" and ev == "推断"
