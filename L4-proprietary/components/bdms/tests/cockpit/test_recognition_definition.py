"""K1/K2 定义基准测试（D20）：无个数黄金单元格，按字典定义做确定性推导锁定。

用最小合成数据穷举判定分支，保证引擎严格实现字典口径而非某个易漂移的总数。
"""
from bdms.modules.cockpit.recognition import (
    Obligation, compute_k1_k2, is_new, norm_contract,
)

ARCHIVED = "交付邮件已归档"
HANDOVER = "验收文件交接中"
DONE = "验收文件已归档"


def _obs(bi, af="2026-06-01", arch="2026-01-01", state=ARCHIVED,
         contract="XSZS001", title="服务A"):
    return Obligation(bi=bi, af_month=af[:7].replace("-", ""),
                      arch_year=arch[:4], state=state,
                      contract=contract, title=title)


def test_is_new_split():
    assert is_new("2026", "2026") is True       # 新签
    assert is_new("2025", "2026") is False      # 递延
    assert is_new("", "2026") is None           # 无归档年→不入两组
    assert is_new("2027", "2026") is None       # 未来年→不入两组


def test_norm_contract_strips_separator_and_bc():
    assert norm_contract("XSZS2609-1") == "XSZS26091"
    assert norm_contract("XSZS200925BC2X25") == "XSZS200925"


def test_k1_recognition_requires_both_delivery_and_finance():
    # 全部新签（归档2026）、AF落2026，4 个履约义务：
    obs = [
        _obs("G1", state=ARCHIVED),                       # 已交付 + 财报入账 → 分子
        _obs("G2", state="实施进行中"),                    # 未交付（即便财报有入账也不计分子）
        _obs("G3", state=DONE),                           # 已交付但财报无入账 → 在途
        _obs("G4", state=HANDOVER, contract="NONE999", title="其他服务"),  # 财报无此合同→待核定、在分母
    ]
    fin_index = {"G1": {"actual": True}, "G2": {"actual": True},
                 "G3": {"actual": False}}
    fin_rows = [
        {"g": "G1", "contract": "XSZS001", "name": "服务A", "actual": True},
        {"g": "G2", "contract": "XSZS001", "name": "服务A", "actual": True},
        {"g": "G3", "contract": "XSZS001", "name": "服务A", "actual": False},
    ]
    out = compute_k1_k2(obs, fin_index, fin_rows, target_year="2026")
    k1 = out["K1"]
    assert k1["denom"] == 4
    assert k1["delivered"] == 3                  # G1,G3,G4
    assert k1["fin_recognized"] == 2             # G1,G2 财报有入账
    assert k1["recognized"] == 1                 # 仅 G1 同时满足
    assert k1["delivery_rate"] == 0.75
    assert k1["recognition_rate"] == 0.25
    assert k1["in_transit"] == 2                 # G3,G4 已交未确收
    # G4 财报无此合同 → no_contract 待核定，仍在分母
    pend = k1["pending"]
    assert len(pend) == 1 and pend[0]["bi"] == "G4"
    assert pend[0]["bucket"] == "no_contract"
    assert k1["pending_no_contract"] == 1
    # K2 为空（无递延项）
    assert out["K2"]["denom"] == 0 and out["K2"]["recognition_rate"] is None


def test_k2_deferred_split_and_fuzzy_candidate_not_counted():
    # 递延（归档2025）：1 精确命中已确收；1 G不命中但同合同+高相似标题→有候选待确认
    obs = [
        _obs("D1", arch="2025-06-01", state=DONE, contract="C1", title="加固服务"),
        _obs("D2", arch="2025-06-01", state=DONE, contract="C1", title="加固服务（单次）"),
    ]
    fin_index = {"D1": {"actual": True}}
    fin_rows = [{"g": "FX", "contract": "C1", "name": "加固服务（单次）", "actual": True}]
    out = compute_k1_k2(obs, fin_index, fin_rows, target_year="2026")
    k2 = out["K2"]
    assert k2["denom"] == 2
    assert k2["recognized"] == 1                 # 仅精确命中 D1
    assert k2["recognition_rate"] == 0.5
    assert k2["pending_has_candidate"] == 1      # D2 模糊候选不自动计入
    cand = k2["pending"][0]
    assert cand["bucket"] == "has_candidate" and cand["candidate_g"] == "FX"
    # 新签 K1 应为空
    assert out["K1"]["denom"] == 0


def test_af_not_in_target_year_excluded():
    obs = [_obs("X1", af="2027-01-01")]          # AF 落 2027 → 不入 2026 分母
    out = compute_k1_k2(obs, {}, [], target_year="2026")
    assert out["K1"]["denom"] == 0 and out["K2"]["denom"] == 0
