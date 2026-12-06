"""P8.0 Ontology Eval Harness (DESIGN-DETAIL-p8 §2 Phase A).

Measures whether the ontology *governance itself* works — not whether the
mechanism code exists (that is the 548-case unit/integration suite) but
whether, on the real ProposalService chain:

- allow cases actually commit and block cases are actually denied
  (fault injection: every rule gets at least one "must be blocked" case);
- the chain ordering invariant holds (trajectory assertion);
- success is stable across repeated runs (pass@1 vs pass@k).

Pure measurement. Eval results are written to ont_eval_* tables but NEVER
participate in any allow/deny decision — the gate and the human reviewer
remain the only authority.

An executor is an injected callable:
    executor(case: dict) -> {
        "decision_code": str,   # e.g. committed | violations | propose_denied
        "trajectory":   [str],  # ordered event names
        "blocked":      bool,
    }
Building an executor against the real ProposalService keeps this module
free of business wiring; see build_proposal_executor / tests.
"""
from __future__ import annotations

import json
import time
from typing import Any, Callable, Dict, List, Optional

Executor = Callable[[Dict[str, Any]], Dict[str, Any]]

_ASSERT_TYPES = {"exact", "contains", "block", "allow", "trajectory"}


class EvalHarness:
    def __init__(self, db: Any):
        self.db = db

    # --- suite / case management ---

    def create_suite(
        self, name: str, target_type: str, target_id: Optional[str],
        domain_id: Optional[int],
    ) -> int:
        now = self.db.get_now()
        cur = self.db.execute(
            "INSERT INTO ont_eval_suite "
            "(name, target_type, target_id, domain_id, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (name, target_type, target_id, domain_id, now),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def add_case(
        self, suite_id: int, kind: str, case_input: Dict[str, Any],
        *, assert_type: str, expected: Any = None, weight: float = 1.0,
    ) -> int:
        if assert_type not in _ASSERT_TYPES:
            raise ValueError(
                f"assert_type must be one of {sorted(_ASSERT_TYPES)}"
            )
        cur = self.db.execute(
            "INSERT INTO ont_eval_case "
            "(suite_id, kind, input, expected, assert_type, weight) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                suite_id, kind,
                json.dumps(case_input, ensure_ascii=False),
                json.dumps(expected, ensure_ascii=False)
                if expected is not None else None,
                assert_type, weight,
            ),
        )
        self.db.commit()
        return int(cur.lastrowid)

    # --- evaluation ---

    @staticmethod
    def _judge(assert_type: str, expected: Any, out: Dict[str, Any]) -> bool:
        code = out.get("decision_code")
        if assert_type == "block":
            # A block case passes only when the gate denied it.
            return bool(out.get("blocked")) and (
                expected is None or code == expected
            )
        if assert_type == "allow":
            return (not out.get("blocked")) and (
                expected is None or code == expected
            )
        if assert_type == "exact":
            return code == expected
        if assert_type == "contains":
            return isinstance(expected, str) and expected in str(code)
        if assert_type == "trajectory":
            # observed trajectory must contain expected as an ordered
            # subsequence (catches commit-before-review style violations).
            traj = list(out.get("trajectory", []))
            seq = list(expected or [])
            i = 0
            for ev in traj:
                if i < len(seq) and ev == seq[i]:
                    i += 1
            return i == len(seq) and len(seq) > 0
        return False

    def run(self, suite_id: int, executor: Executor, k: int = 1) -> Dict[str, Any]:
        if k < 1:
            raise ValueError("k must be >= 1")
        cases = self.db.execute(
            "SELECT * FROM ont_eval_case WHERE suite_id = ? ORDER BY id",
            (suite_id,),
        ).fetchall()
        now = self.db.get_now()
        run_cur = self.db.execute(
            "INSERT INTO ont_eval_run "
            "(suite_id, run_at, pass_count, fail_count, total, pass1, passk, k) "
            "VALUES (?, ?, 0, 0, 0, 0, 0, ?)",
            (now, suite_id, k),
        )
        self.db.commit()
        run_id = int(run_cur.lastrowid)

        total_pass1 = 0
        total_attempts = 0
        case_fail = 0

        for case_row in cases:
            case = dict(case_row)
            case_input = json.loads(case["input"])
            expected = (
                json.loads(case["expected"])
                if case["expected"] is not None else None
            )
            assert_type = case["assert_type"]
            passed_k = True
            for attempt in range(1, k + 1):
                t0 = time.perf_counter()
                try:
                    out = executor(case_input)
                    passed = self._judge(assert_type, expected, out)
                    detail = None
                    code = out.get("decision_code")
                except Exception as exc:  # an executor blow-up = failure
                    passed = False
                    code = "error"
                    detail = f"{type(exc).__name__}: {exc}"
                    out = {}
                latency_ms = (time.perf_counter() - t0) * 1000.0
                total_attempts += 1
                total_pass1 += 1 if passed else 0
                passed_k = passed_k and passed
                self.db.execute(
                    "INSERT INTO ont_eval_result "
                    "(run_id, case_id, attempt, passed, decision_code, "
                    " latency_ms, detail) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (run_id, case["id"], attempt, 1 if passed else 0,
                     code, latency_ms, detail),
                )
            if not passed_k:
                case_fail += 1

        total_cases = len(cases)
        pass1 = total_pass1 / total_attempts if total_attempts else 0.0
        # pass@k: fraction of cases that passed on EVERY one of k attempts
        passk = (
            (total_cases - case_fail) / total_cases if total_cases else 0.0
        )
        self.db.execute(
            "UPDATE ont_eval_run SET pass_count=?, fail_count=?, total=?, "
            "pass1=?, passk=? WHERE id=?",
            (total_cases - case_fail, case_fail, total_cases,
             round(pass1, 6), round(passk, 6), run_id),
        )
        self.db.commit()
        return {
            "run_id": run_id, "suite_id": suite_id, "k": k,
            "pass_count": total_cases - case_fail,
            "fail_count": case_fail, "total": total_cases,
            "pass1": round(pass1, 6), "pass3": round(passk, 6) if k >= 3
            else None,
            "passk": round(passk, 6),
        }

    # --- formalization / fault-injection coverage ---

    def coverage(self, target_db: Any, suite_id: Optional[int] = None) -> Dict[str, Any]:
        """Measure executable-rule binding over action types.

        formalization_coverage: share of active action types that have an
            executable precondition bound (not a rule living only in prose).
        fault_injection_coverage: share of those action types covered by at
            least one block (fault-injection) case in the given suite.
        """
        rows = target_db.execute(
            "SELECT id, name, precondition FROM ont_action_type "
            "WHERE status = 'active'"
        ).fetchall()
        total = len(rows)
        formalized = 0
        covered = 0
        block_names: set = set()
        if suite_id is not None:
            crows = self.db.execute(
                "SELECT c.input, c.assert_type FROM ont_eval_case c "
                "JOIN ont_eval_suite s ON s.id = c.suite_id "
                "WHERE c.suite_id = ? AND c.assert_type = 'block'",
                (suite_id,),
            ).fetchall()
            for r in crows:
                inp = json.loads(r["input"])
                # block coverage keyed by the suite target action name
                tgt = self.db.execute(
                    "SELECT target_id FROM ont_eval_suite WHERE id=?",
                    (suite_id,),
                ).fetchone()
                if tgt and tgt["target_id"]:
                    block_names.add(tgt["target_id"])
        for r in rows:
            has_pre = bool(r["precondition"] and r["precondition"].strip())
            if has_pre:
                formalized += 1
            if has_pre and r["name"] in block_names:
                covered += 1
        denom = formalized
        return {
            "action_type_count": total,
            "formalized_action_types": formalized,
            "formalization_coverage": (
                formalized / total if total else 1.0
            ),
            "fault_injection_coverage": (
                covered / denom if denom else 1.0
            ),
        }

