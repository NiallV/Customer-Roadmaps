"""
conftest.py — Shared pytest fixtures used across all tests.

All tests run in offline mode (no OPENAI_API_KEY set) so they work
in any environment without API credentials.
"""

import os
import sys
from pathlib import Path

import pytest

# Ensure the src/ directory is on sys.path so `import roadmap` works
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

# Ensure no LLM calls during tests
os.environ.pop("OPENAI_API_KEY", None)


@pytest.fixture
def sf_source():
    from roadmap.sources.fixtures import FixtureSalesforceSource
    return FixtureSalesforceSource()


@pytest.fixture
def jira_source():
    from roadmap.sources.fixtures import FixtureJiraSource
    return FixtureJiraSource()


@pytest.fixture
def capabilities():
    from roadmap.sources.fixtures import load_capability_map
    return load_capability_map()


@pytest.fixture
def all_accounts(sf_source):
    return sf_source.get_accounts()


@pytest.fixture
def all_initiatives(jira_source):
    return jira_source.get_initiatives()
