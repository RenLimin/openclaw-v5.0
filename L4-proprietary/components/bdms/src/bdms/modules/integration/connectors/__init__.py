"""Connectors package for data integration module (v2).

All connectors auto-register via ConnectorRegistry.register.
Legacy connectors (oa / ones / timesheet) were removed in the
component slim-down (2026-12-18); the daily ONES collection now runs
through integration/adapters/ones_graphql directly (bclass_daily).
"""
from .wecom_doc_connector import WecomDocConnector
from .local_import_connector import LocalImportConnector

__all__ = [
    "WecomDocConnector",
    "LocalImportConnector",
]
