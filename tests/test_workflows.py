"""GitHub Actions settings that are easy to lose in an edit."""
import re
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


@pytest.mark.parametrize("name", ["tests.yml", "pages.yml"])
def test_workflow_declares_a_read_only_token_for_the_code(name):
    # Without a top-level block, GITHUB_TOKEN gets the repository default, which can be write access.
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    assert re.search(r"^permissions:\n  contents: read$", text, re.M)
