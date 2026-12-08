import json
import os
from contextlib import ExitStack
from pathlib import Path

import pytest

from sample_data import hash_fields
from scenario_answers import interpret

pytestmark = pytest.mark.live
CASE = Path(__file__).resolve().parents[1] / "three_agencies.json"


def publish(instance, data, content):
    observation = instance.create("HashArtifact", hash_fields(content), "public")
    media = instance.create("MediaInstance", {"media_type": "image"}, "public")
    instance.link("describes", observation, media)
    case = instance.create("Case", {"name": data["case"]}, data["case_visibility"])
    membership = instance.link("belongs-to", media, case)
    if "filename" in data:
        hint = instance.create("KeywordArtifact", {"source": "filename", "value": data["filename"]}, "public")
        instance.link("describes", hint, media)
    if data["case_visibility"] == "private":
        return {case["id"], membership["id"]}
    return set()


def test_three_agencies(tmp_path):
    url = os.environ.get("EVALUATION_DATABASE_URL")
    if not url:
        pytest.skip("Set EVALUATION_DATABASE_URL for the live scenario")
    import psycopg
    from live_setup import running_instance

    case = json.loads(CASE.read_text())
    content = case["file_content"].encode()
    report = {"case": case["title"], "phases": [], "status": "incomplete"}
    output = Path(os.environ.get("SCENARIO_REPORT", tmp_path / "scenario.json"))
    output.write_text(json.dumps(report, indent=2))
    with psycopg.connect(url, autocommit=True) as admin, ExitStack() as stack:
        organizations = [*case["sources"], case["recipient"]]
        instances = {
            org: stack.enter_context(running_instance(admin, url, org, 18201 + i, tmp_path / (org + ".json")))
            for i, org in enumerate(organizations)
        }
        recipient = instances[case["recipient"]]
        subscriptions = {}
        hidden_ids = set()
        for org, data in case["sources"].items():
            provider = instances[org]
            hidden_ids.update(publish(provider, data, content))
            subscriptions[org] = {"url": provider.url, "key": provider.issue_key(recipient.organization)}
        recipient.configure_subscriptions(subscriptions)
        for phase in case["phases"]:
            if phase["pull"]:
                recipient.pull(provider=phase["pull"])
            objects = recipient.request("GET", "/objects")["items"]
            hits = recipient.request("GET", "/correlations")["items"]
            answers = interpret(objects, hits, hidden_ids, hash_fields(content)["value"])
            checks = {
                question: {"expected": expected, "observed": answers[question], "passed": answers[question] == expected}
                for question, expected in phase["expected"].items()
            }
            report["phases"].append({"name": phase["name"], "checks": checks, "objects": objects, "correlations": hits})
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    passed = all(check["passed"] for phase in report["phases"] for check in phase["checks"].values())
    report["status"] = "passed" if passed else "failed"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    assert passed, f"Abweichung vom Sollzustand: {output}"
