import os
from uuid import uuid4

import httpx
import pytest

from sample_data import hash_fields

pytestmark = pytest.mark.live


@pytest.fixture
def agencies(tmp_path):
    import psycopg
    from live_setup import running_instance

    url = os.environ.get("EVALUATION_DATABASE_URL")
    if not url:
        pytest.skip("Set EVALUATION_DATABASE_URL for the live tests")
    with psycopg.connect(url, autocommit=True) as admin:
        with running_instance(admin, url, "org-a", 18101, tmp_path / "a.json") as a:
            with running_instance(admin, url, "org-b", 18102, tmp_path / "b.json") as b:
                yield a, b


def publish_case(a, case_visibility="public"):
    first = a.create("HashArtifact", hash_fields(), "public")
    media = a.create("MediaInstance", {"media_type": "image"}, "public")
    case = a.create("Case", {"name": "First case"}, case_visibility)
    describes = a.link("describes", first, media)
    belongs = a.link("belongs-to", media, case)
    return first, media, case, describes, belongs


def assert_pair(b, first, second):
    result = b.request("GET", "/correlations")
    assert result["total"] == 1
    hit, = result["items"]
    assert {hit["left_id"], hit["right_id"]} == {first["id"], second["id"]}
    assert (hit["rule"], hit["rule_version"]) == ("exact-hash", "1")
    return hit["left_contexts"] if hit["left_id"] == first["id"] else hit["right_contexts"]


def test_h01_manual_exchange_private_context_and_keys(agencies):
    a, b = agencies
    first, media, case, describes, belongs = publish_case(a, case_visibility="private")
    a.create("HashArtifact", hash_fields())  # Private comparison object at the provider.
    other = b.create("HashArtifact", hash_fields(), "public")
    key = a.issue_key("org-b")
    b.subscribe(a.url, key)
    assert b.request("GET", "/objects")["items"] == [other]
    assert b.request("GET", "/correlations")["total"] == 0
    assert b.pull()["inserted"] == 3
    assert assert_pair(b, first, other) == [
        {"media_instance_id": media["id"], "relation_ids": [describes["id"]]}]
    exported = a.request("GET", "/exchange/public", token=key)["objects"]
    assert {obj["id"] for obj in exported} == {obj["id"] for obj in (first, media, describes)}
    for hidden in [case, belongs]:
        missing = hidden["type"] + ":org-a:" + str(uuid4())
        assert b.request("GET", "/objects/" + hidden["id"], expected=404) == b.request(
            "GET", "/objects/" + missing, expected=404)
    with httpx.Client(base_url=b.url, trust_env=False) as second_client:
        response = second_client.get("/objects", headers={"Authorization": "Bearer " + b.token})
        assert response.status_code == 200 and response.json() == b.request("GET", "/objects")
    b.link("describes", other, media)
    foreign = b.issue_key("org-c")
    assert b.request("GET", "/exchange/public", token=foreign)["objects"] == [other]
    a.request("PUT", f"/objects/{media['id']}/visibility", {"visibility": "private"})
    assert a.request("GET", "/objects/" + media["id"]) == media
    assert a.history(media) == [media]
    assert a.request("GET", "/exchange/public", token=key)["objects"] == [first]
    assert b.pull()["inserted"] == 0
    assert b.request("GET", "/objects/" + media["id"]) == media
    for invalid in ["unknown" * 8, foreign]:
        a.request("GET", "/exchange/public", token=invalid, expected=401)
    a.request("GET", "/objects", token=key, expected=401)
    a.request("DELETE", "/subscribers/org-b")
    a.request("GET", "/exchange/public", token=key, expected=401)
    b.pull(expected=502)


def test_h02_repeat_correction_and_restart(agencies):
    a, b = agencies
    first, media, case, describes, belongs = publish_case(a)
    other = b.create("HashArtifact", hash_fields())
    b.subscribe(a.url, a.issue_key("org-b"))
    assert b.pull()["inserted"] == 5
    paths = assert_pair(b, first, other)
    assert {p.get("context_id") for p in paths} == {None, case["id"]}
    initial = b.request("GET", "/objects")
    histories = [b.history(obj) for obj in initial["items"]]
    repeated = b.pull()
    assert (repeated["status"], repeated["inserted"]) == ("already-present", 0)
    assert b.request("GET", "/objects") == initial
    assert [b.history(obj) for obj in initial["items"]] == histories
    assert assert_pair(b, first, other) == paths
    version_path = f"/objects/{belongs['id']}/versions"
    changes = {"expected_version": 1, "changes": {"status": "inactive"}}
    b.request("POST", version_path, changes, expected=409)
    correction = a.request("POST", version_path, changes, expected=201)
    a.request("POST", version_path, changes, expected=409)
    assert b.pull()["inserted"] == 1
    expected_paths = [{"media_instance_id": media["id"], "relation_ids": [describes["id"]]}]
    assert assert_pair(b, first, other) == expected_paths
    assert b.history(belongs) == [belongs, correction]
    before = b.request("GET", "/objects")
    b.stop()
    b.start()
    assert b.request("GET", "/objects") == before
    assert b.history(belongs) == [belongs, correction]
    assert assert_pair(b, first, other) == expected_paths


def test_h03_controlled_packages_are_accepted_atomically(agencies):
    from live_setup import controlled_provider

    a, b = agencies
    first, media, case, describes, belongs = publish_case(a)
    key = a.issue_key("org-b")
    original = a.request("GET", "/exchange/public", token=key)
    correction = a.request("POST", f"/objects/{belongs['id']}/versions",
                           {"expected_version": 1, "changes": {"status": "inactive"}}, expected=201)
    complete = a.request("GET", "/exchange/public", token=key)
    local = b.create("HashArtifact", hash_fields())
    with controlled_provider(key) as (url, feed):
        b.subscribe(url, key)
        for missing in [media, belongs]:
            feed["package"] = {**complete, "objects": [obj for obj in complete["objects"] if obj != missing]}
            b.pull(expected=409)
            assert b.request("GET", "/objects")["items"] == [local]
            assert b.request("GET", "/correlations")["total"] == 0
        feed["package"] = {**complete, "objects": list(reversed(complete["objects"]))}
        assert b.pull()["inserted"] == 6
        before = b.request("GET", "/objects")
        probe = a.create("Case", {"name": "New valid object"}, "public")
        conflict = {**case, "name": "Conflicting name"}
        invalid_attribute = {**case, "unknown_field": "example"}
        invalid_origin = {**case, "created_by": "org-c"}
        variants = [
            ({**original, "objects": [probe, conflict]}, 409),
            ({**original, "objects": [probe, local]}, 409),
            ({**original, "objects": [probe, invalid_origin]}, 502),
            ({**original, "objects": [probe, invalid_attribute]}, 502),
            ({**original, "objects": [probe], "schema_version": "2.1"}, 502),
            ({name: value for name, value in original.items() if name != "sender"}, 502),
        ]
        for package, status in variants:
            feed["package"] = package
            b.pull(expected=status)
            assert b.request("GET", "/objects") == before
            assert b.history(case) == [case] and b.history(belongs) == [belongs, correction]
        feed["package"] = original
        assert b.pull()["inserted"] == 0
        assert b.history(belongs) == [belongs, correction]
        assert assert_pair(b, first, local) == [
            {"media_instance_id": media["id"], "relation_ids": [describes["id"]]}]
