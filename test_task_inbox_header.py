"""The header: HQ DASH with an Expenses link where Expenses is present, TODOOM alone where it is not.

The published app leaves Expenses out, so these tests pass whether or not its module is here.
"""

import json
import subprocess
import sys
from pathlib import Path

EXPENSES_MODULE = Path(__file__).parent / "src" / "task_inbox" / "expenses.py"

# Fetches the page from a fresh import of the app. With "hide" first, the Expenses
# module is hidden from the import system, as if it had been left out. The page
# and the status of /expenses are written to the file named second.
_FETCH_PAGE = """
import json, pathlib, sys
if sys.argv[1] == "hide":
    sys.modules["task_inbox.expenses"] = None
from task_inbox.runner import app
response = app.test_client().get("/")
expenses = app.test_client().get("/expenses")
result = {"page": response.get_data(as_text=True), "expenses_status": expenses.status_code}
pathlib.Path(sys.argv[2]).write_text(json.dumps(result))
"""


def _fetch(mode: str, tmp_path: Path) -> dict:
    env = {
        "TASK_INBOX_DATA_DIR": str(tmp_path / "tasks"),
        "EXPENSES_DATA_DIR": str(tmp_path / "expenses"),
        "EXPENSES_RAMP_DRY_RUN": "1",
        "PATH": "/usr/bin:/bin",
    }
    result_path = tmp_path / "result.json"
    subprocess.run(
        [sys.executable, "-c", _FETCH_PAGE, mode, str(result_path)],
        capture_output=True, text=True, check=True, env=env, timeout=60,
    )
    return json.loads(result_path.read_text())


def test_without_expenses_the_header_reads_todoom_alone(tmp_path: Path) -> None:
    result = _fetch("hide", tmp_path)
    page = result["page"]
    assert "<title>TODOOM</title>" in page
    assert 'class="wordmark" href="/" aria-current="page">TODOOM</a>' in page
    assert "HQ DASH" not in page
    assert "/expenses" not in page
    assert "__HEADER__" not in page and "__TITLE__" not in page
    assert result["expenses_status"] == 404


def test_with_expenses_the_header_switches_between_the_two(tmp_path: Path) -> None:
    result = _fetch("keep", tmp_path)
    page = result["page"]
    if not EXPENSES_MODULE.exists():
        # A copy without Expenses (the published app) behaves as if it were hidden.
        assert "HQ DASH" not in page and "/expenses" not in page
        assert result["expenses_status"] == 404
        return
    assert "<title>HQ DASH</title>" in page
    assert '<span class="hq">HQ DASH</span>' in page
    assert '<a class="wordmark" href="/expenses">EXPENSES</a>' in page
    assert result["expenses_status"] == 200
