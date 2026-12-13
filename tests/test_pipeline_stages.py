"""#38: pipeline/stages.json must declare every script the workflows run."""

import json
from pathlib import Path

from mail_sovereignty import contrib

ROOT = Path(__file__).resolve().parent.parent
STAGES = json.loads((ROOT / "pipeline" / "stages.json").read_text(encoding="utf-8"))[
    "stages"
]
WORKFLOWS = ["nightly.yml", "eu-security.yml", "deploy.yml", "indexnow.yml"]


def test_every_workflow_script_is_a_declared_stage():
    texts = [
        (ROOT / ".github" / "workflows" / w).read_text(encoding="utf-8")
        for w in WORKFLOWS
    ]
    assert contrib.missing_stages(STAGES, texts) == set()


def test_stage_ids_unique_and_scripts_exist():
    ids = [s["id"] for s in STAGES]
    assert len(ids) == len(set(ids))
    for s in STAGES:
        for part in s["cmd"]:
            if part.startswith("scripts/"):
                assert (ROOT / part).exists(), f"{s['id']}: {part} missing"
        assert s["kind"] in {"fetch", "scan", "transform", "check", "publish"}
        assert isinstance(s["network"], bool)


def test_offline_default_needs_no_network():
    for s in STAGES:
        if s.get("offline_default"):
            assert s["network"] is False, s["id"]
