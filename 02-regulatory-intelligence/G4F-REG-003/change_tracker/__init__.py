"""Local-first regulatory document change comparison and review queue."""

from .tracker import compare_snapshots, record_disposition

__all__ = ["compare_snapshots", "record_disposition"]
