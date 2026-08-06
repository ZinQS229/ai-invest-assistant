"""Tests for the initial package metadata."""

from ai_invest_assistant import __version__


def test_package_exposes_version() -> None:
    """The package exposes its public version for tools and diagnostics."""
    assert __version__ == "0.1.0"
