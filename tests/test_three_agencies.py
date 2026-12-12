import json
import os
from contextlib import ExitStack
from pathlib import Path

import pytest

from sample_data import EVENT_TIME, hash_fields
from scenario_answers import interpret

pytestmark = pytest.mark.live
CASE = Path(__file__).resolve().parents[1] / "three_agencies.json"


def publish(instance, data, local):
    visibility = "private" if local else "public"
    case = instance.create("Case", {"name": data["case"]}, data["case_visibility"])
    labels, private_ids = {}, set()
    series = {}
    for record in data["media"]:
        media = instance.create("MediaInstance", {"media_type": "image"}, visibility)
        labels[media["id"]] = record["media"]
        for name in record.get("series", []):
            if name not in series:
                series[name] = instance.create("Series", {"name": name, "description": "Synthetic media series"}, visibility)
            instance.link("instance-of", media, series[name], visibility)
        membership = instance.link("belongs-to", media, case, visibility)
        if not local and data["case_visibility"] == "private":
            private_ids.update([case["id"], membership["id"]])
        artifacts = [("HashArtifact", hash_fields(record["content"].encode()))]
        if "filename" in record:
            artifacts.append(("KeywordArtifact", {"source": "filename", "value": record["filename"]}))
        if "hosting" in record:
            artifacts.append(("HostingReference", {"resource": record["hosting"], "observed_at": EVENT_TIME}))
        for kind, fields in artifacts:
            observation = instance.create(kind, fields, visibility)
            instance.link("describes", observation, media, visibility)
    return labels, private_ids


def test_three_agencies(tmp_path):
    url = os.environ.get("EVALUATION_DATABASE_URL")
    if not url:
        pytest.skip("Set EVALUATION_DATABASE_URL for the live scenario")
    import psycopg
    from live_setup import running_instance

    case = json.loads(CASE.read_text())
    report = {"case": case["title"], "phases": [], "status": "incomplete"}
    output = Path(os.environ.get("SCENARIO_REPORT", tmp_path / "scenario.json"))
    output.write_text(json.dumps(report, indent=2))
    with psycopg.connect(url, autocommit=True) as admin, ExitStack() as stack:
        organizations = case["agencies"]
        instances = {
            org: stack.enter_context(running_instance(admin, url, org, 18201 + i, tmp_path / (org + ".json")))
            for i, org in enumerate(organizations)
        }
        recipient = instances[case["recipient"]]
        subscriptions = {}
        hidden_ids = set()
        labels = {}
        contents = set()
        for org, data in organizations.items():
            provider = instances[org]
            names, hidden = publish(provider, data, provider is recipient)
            labels.update(names)
            hidden_ids.update(hidden)
            contents.update(r["content"] for r in data["media"])
            if provider is recipient:
                continue
            subscriptions[org] = {"url": provider.url, "key": provider.issue_key(recipient.organization)}
        recipient.configure_subscriptions(subscriptions)
        for phase in case["phases"]:
            if phase["pull"]:
                recipient.pull(provider=phase["pull"])
            objects = recipient.request("GET", "/objects")["items"]
            hits = recipient.request("GET", "/correlations")["items"]
            answers = interpret(objects, hits, labels, contents, hidden_ids)
            checks = {
                question: {"expected": expected, "observed": answers[question], "passed": answers[question] == expected}
                for question, expected in phase["expected"].items()
            }
            report["phases"].append({"name": phase["name"], "checks": checks, "objects": objects, "correlations": hits})
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    passed = all(check["passed"] for phase in report["phases"] for check in phase["checks"].values())
    report["status"] = "passed" if passed else "failed"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    assert passed, f"Deviation from the expected state: {output}"
