"""Automated data cleaning & profiling engine (no web code in here)."""

from .pipeline import AnalysisResult, analyze, rerun, with_target

__all__ = ["AnalysisResult", "analyze", "rerun", "with_target"]
