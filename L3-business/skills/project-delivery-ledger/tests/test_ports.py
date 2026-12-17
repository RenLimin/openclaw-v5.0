"""PDL-REQ-02: ports are Protocols only; L3 provides no implementations."""
import inspect
import re
import pathlib

from pdl import ports

SKILL_ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_project_source_protocol_methods():
    assert hasattr(ports.ProjectSource, "resolve_candidates")
    assert hasattr(ports.ProjectSource, "enumerate_projects")
    assert hasattr(ports.ProjectSource, "enumerate_work_items")
    assert hasattr(ports.ProjectSource, "enumerate_obligations")
    assert hasattr(ports.ProjectSource, "snapshot_proof")
    assert getattr(ports.ProjectSource, "_is_runtime_protocol", False) is True


def test_contract_source_protocol_methods():
    assert hasattr(ports.ContractSource, "resolve_candidates")
    assert hasattr(ports.ContractSource, "enumerate_contracts")
    assert hasattr(ports.ContractSource, "snapshot_proof")
    assert getattr(ports.ContractSource, "_is_runtime_protocol", False) is True


def test_signatures_match_design_section2():
    sig = inspect.signature(ports.ProjectSource.enumerate_projects)
    params = list(sig.parameters)
    assert params == ["self", "customer"]
    sig2 = inspect.signature(ports.ProjectSource.enumerate_work_items)
    assert list(sig2.parameters) == ["self", "project"]
    sig3 = inspect.signature(ports.ProjectSource.enumerate_obligations)
    assert list(sig3.parameters) == ["self", "project"]
    sig4 = inspect.signature(ports.ContractSource.enumerate_contracts)
    assert list(sig4.parameters) == ["self", "client"]
    sig5 = inspect.signature(ports.ProjectSource.resolve_candidates)
    assert list(sig5.parameters) == ["self", "customer_ref"]


def test_no_source_implementation_in_l3():
    """No class in ports.py should provide concrete data access — Protocol methods only."""
    src = (SKILL_ROOT / "pdl" / "ports.py").read_text(encoding="utf-8")
    # No network/file/open/requests calls in the port module.
    assert "open(" not in src
    assert "requests" not in src
    # At least the two Protocols exist.
    assert re.search(r"class ProjectSource\(Protocol\)", src)
    assert re.search(r"class ContractSource\(Protocol\)", src)
