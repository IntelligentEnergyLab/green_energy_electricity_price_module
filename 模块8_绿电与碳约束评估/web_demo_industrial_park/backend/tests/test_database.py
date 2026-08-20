from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import Database
from engine import load_config


def test_policy_versions_and_workflow_are_append_only(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    cfg = load_config()
    p1 = db.ensure_default_policy(cfg)
    p2 = db.create_policy({"green_target": 75, "carbon_budget": 2800, "cost_budget": 6500000, "cfe_target": 65}, cfg)
    assert p2["version"] == p1["version"] + 1
    fake = {"summary": {"selected_solution_id": "SOL-001"}}
    run_id = db.save_run("v1", "abc", p2, {}, fake)
    rec = db.run(run_id)["recommendations"][0]
    with pytest.raises(ValueError):
        db.transition(rec["recommendation_id"], "APPROVED", "tester", "skip review")
    db.transition(rec["recommendation_id"], "REVIEW", "tester", "submit")
    db.transition(rec["recommendation_id"], "APPROVED", "tester", "approve")
    assert db.recommendations()[0]["status"] == "APPROVED"
