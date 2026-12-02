"""Shared pytest fixtures for isolated temporary SQLite databases."""

from pathlib import Path
import pytest

from simulation.orchestrator import SecurityOrchestrator


@pytest.fixture
def orch(tmp_path: Path) -> SecurityOrchestrator:
    db_path = tmp_path / "test_security.db"
    return SecurityOrchestrator(db_path=db_path, use_real_vlm=False, render_images=False)
