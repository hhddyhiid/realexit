"""Compatibility shim for the original scaffold imports."""
from realexit.exit_model import exit_into_pool, haircut, ladder, realise, reasons, verdict
from realexit.report import Dependencies, ReportError, build_report

# Original scaffold exported this spelling.
_verdict = verdict

__all__ = ["exit_into_pool", "haircut", "ladder", "realise", "reasons", "verdict", "_verdict", "Dependencies", "ReportError", "build_report"]
