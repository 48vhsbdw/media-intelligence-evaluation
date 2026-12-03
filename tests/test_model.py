import pytest
from pydantic import ValidationError

from media_intelligence.core import (Rejected, correlation_page, create, import_package,
                                     latest, new_version, public_package)
from media_intelligence.models import CreateRequest, Package, VersionRequest
from sample_data import EVENT_TIME, MODIFIED, ORIGINAL, differing_observations, hash_fields, observation_fields


def make(kind, org="org-a", **fields):
    return create(CreateRequest(type=kind, data=fields), org)


def relation(kind, source, target, org="org-a"):
    return make("Relation", org, relation_type=kind, source={"id": source.id},
                target={"id": target.id})


def revise(objects, obj, org="org-a", **changes):
    request = VersionRequest(expected_version=obj.version, changes=changes)
    return new_version(objects, obj.id, request, org)


def export(objects, private=()):
    visibility = {obj.id: "public" for obj in objects if obj.id not in private}
    return public_package(objects, visibility, "org-a", "org-b")


def receive(existing, package):
    return import_package(existing, package, "org-a", "org-b", {"org-a"})


def page(objects, org="org-a"):
    return correlation_page(objects, org, 0, 100)


def paths_for(hit, observation):
    for side in ("left", "right"):
        if hit[side + "_id"] == observation.id:
            return hit[side + "_contexts"]
    raise AssertionError("Expected observation missing from pair")


def membership(org="org-a"):
    observation = make("HashArtifact", org, **hash_fields())
    media = make("MediaInstance", org, media_type="image")
    case = make("Case", org, name="Sample case")
    describes = relation("describes", observation, media, org)
    belongs = relation("belongs-to", media, case, org)
    return observation, media, case, describes, belongs


def test_m01_shared_media_and_serialization():
    first, media, case, describes, belongs = membership()
    second = make("HashArtifact", **hash_fields())
    keyword = make("KeywordArtifact", source="filename", value="sample")
    other_case = make("Case", name="Second case")
    series = make("Series", name="Sample series", description="Synthetic")
    second_edge = relation("describes", second, media)
    other_membership = relation("belongs-to", media, other_case)
    series_membership = relation("instance-of", media, series)
    objects = [first, second, keyword, media, case, other_case, series, describes,
               second_edge, relation("describes", keyword, media), belongs,
               other_membership, series_membership]
    restored = Package.model_validate_json(export(objects).model_dump_json())
    assert sorted(restored.objects, key=lambda x: x.id) == sorted(objects, key=lambda x: x.id)
    result = page(restored.objects)
    assert result["total"] == 1
    hit, = result["items"]
    assert {hit["left_id"], hit["right_id"]} == {first.id, second.id}
    for observation, edge in [(first, describes), (second, second_edge)]:
        paths = paths_for(hit, observation)
        assert {p["media_instance_id"] for p in paths} == {media.id}
        assert {tuple(p["relation_ids"]) for p in paths} == {
            (edge.id,), (edge.id, belongs.id), (edge.id, other_membership.id),
            (edge.id, series_membership.id)}
        assert {p.get("context_id") for p in paths} == {None, case.id, other_case.id, series.id}


@pytest.mark.parametrize("scope", ["same-case", "two-cases", "two-organizations"])
def test_m02_exact_pairs_and_contexts(scope):
    right_org = "org-b" if scope == "two-organizations" else "org-a"
    first_case = make("Case", name="First")
    second_case = first_case if scope == "same-case" else make("Case", right_org, name="Second")
    first_media = make("MediaInstance", media_type="image")
    second_media = make("MediaInstance", right_org, media_type="image")
    left = [first_case, first_media, relation("belongs-to", first_media, first_case)]
    right = [second_media, relation("belongs-to", second_media, second_case, right_org)]
    if second_case != first_case:
        right.append(second_case)
    expected = {}
    for kind, fields, rule in observation_fields():
        first = make(kind, **fields)
        other = make(kind, right_org, **fields)
        left.extend([first, relation("describes", first, first_media)])
        right.extend([other, relation("describes", other, second_media, right_org)])
        expected[rule] = first, other
    for kind, fields in differing_observations():
        right.append(make(kind, right_org, **fields))
    robust = [make("HashArtifact", org, algorithm="pdq", algorithm_version=version,
                   encoding="hex", value="aa", calculated_at=EVENT_TIME)
              for org, version in [("org-a", "1"), (right_org, "2")]]
    left.append(robust[0])
    right.append(robust[1])
    objects = left + right
    if scope == "two-organizations":
        objects, inserted = receive(right, export(left))
        assert inserted == len(left)
    before = [obj.model_dump_json() for obj in objects]
    result = page(objects, right_org)
    assert result["total"] == len(result["items"]) == 4
    assert {hit["rule"] for hit in result["items"]} == set(expected)
    assert set(result["unsupported_observations"]) == {obj.id for obj in robust}
    for hit in result["items"]:
        first, other = expected[hit["rule"]]
        assert {hit["left_id"], hit["right_id"]} == {first.id, other.id}
        assert (hit["rule_version"], hit["match_type"]) == ("1", "exact-value")
        for obj, media, case in [(first, first_media, first_case), (other, second_media, second_case)]:
            paths = paths_for(hit, obj)
            assert {p["media_instance_id"] for p in paths} == {media.id}
            assert {p.get("context_id") for p in paths} == {None, case.id}
    assert [obj.model_dump_json() for obj in objects] == before


def test_m03_authority_and_relation_versions():
    first, media, case, describes, belongs = membership()
    other = make("HashArtifact", **hash_fields())
    objects = [first, media, case, describes, belongs, other]
    updated = revise(objects, case, name="Corrected case")
    assert (updated.id, updated.version, updated.previous_version) == (case.id, 2, 1)
    objects.append(updated)
    with pytest.raises(Rejected):
        revise(objects, case, name="Stale change")
    with pytest.raises(Rejected):
        revise(objects, updated, "org-b", name="Foreign change")
    with pytest.raises(Rejected):
        make("Case", name="Foreign claim", created_by="org-b")
    for changes in ({"source": {"id": case.id}}, {"target": {"id": media.id}},
                    {"relation_type": "related-to"}):
        with pytest.raises(Rejected):
            revise(objects, belongs, **changes)
    inactive = revise(objects, belongs, status="inactive")
    active = revise(objects + [inactive], inactive, status="active")
    for version, enabled in [(inactive, False), (active, True)]:
        objects.append(version)
        hit, = page(objects)["items"]
        assert {hit["left_id"], hit["right_id"]} == {first.id, other.id}
        paths = paths_for(hit, first)
        assert any(p.get("context_id") == case.id for p in paths) == enabled
    assert [(x.version, x.status) for x in objects if x.id == belongs.id] == [
        (1, "active"), (2, "inactive"), (3, "active")]


def test_m04_repeat_conflict_and_late_delivery():
    first, media, case, describes, belongs = membership()
    initial = [first, media, case, describes, belongs]
    other = make("HashArtifact", "org-b", **hash_fields())
    received, count = receive([other], export(initial))
    assert count == len(initial)
    repeated, count = receive(received, export(initial))
    assert count == 0 and repeated == received
    assert page(repeated, "org-b") == page(received, "org-b")
    hit, = page(received, "org-b")["items"]
    assert {hit["left_id"], hit["right_id"]} == {first.id, other.id}
    inactive = revise(initial, belongs, status="inactive")
    corrected, count = receive(received, export(initial + [inactive]))
    assert count == 1
    late, count = receive(corrected, export(initial))
    assert count == 0 and late == corrected
    assert all(p.get("context_id") != case.id for p in paths_for(page(late, "org-b")["items"][0], first))
    original = export(initial)
    conflicting = case.model_copy(update={"name": "Contradiction"})
    with pytest.raises(Rejected):
        receive(received, export([conflicting]))
    with pytest.raises(Rejected):
        receive(received, original.model_copy(update={"objects": [other]}))
    false_sender = export(initial + [inactive]).model_copy(update={"sender": "org-c"})
    with pytest.raises(Rejected):
        receive(received, false_sender)
    inconsistent = original.model_dump(mode="json")
    inconsistent["objects"][0]["created_by"] = "org-c"
    with pytest.raises(ValidationError):
        Package.model_validate(inconsistent)
    assert latest(received)[case.id] == case and latest(received)[belongs.id].status == "active"


def test_m05_dependencies_visibility_and_forwarding():
    first, media, case, describes, belongs = membership()
    updated = revise([case], case, name="Updated case")
    objects = [first, media, case, describes, belongs, updated]
    package = export(objects)
    for missing in [media, case]:
        incomplete = [obj for obj in package.objects if obj != missing]
        with pytest.raises(Rejected):
            receive([], package.model_copy(update={"objects": incomplete}))
    reversed_package = package.model_copy(update={"objects": list(reversed(package.objects))})
    direct, count = receive([], package)
    reversed_result, other_count = receive([], reversed_package)
    assert count == other_count == 6 and set(x.model_dump_json() for x in direct) == {
        x.model_dump_json() for x in reversed_result}
    other = make("HashArtifact", "org-b", **hash_fields())
    hidden = make("HashArtifact", **hash_fields())
    visible = export(objects, private={case.id})
    assert {obj.id for obj in visible.objects} == {first.id, media.id, describes.id}
    extra_hidden = export(objects + [hidden], private={case.id, hidden.id})
    received, _ = receive([other], visible)
    control, _ = receive([other], extra_hidden)
    assert page(received, "org-b") == page(control, "org-b")
    hit, = page(received, "org-b")["items"]
    assert paths_for(hit, first) == [{"media_instance_id": media.id, "relation_ids": [describes.id]}]
    withdrawn = export(objects, private={case.id, first.id})
    assert {obj.id for obj in withdrawn.objects} == {media.id}
    retained, count = receive(received, withdrawn)
    assert count == 0 and retained == received and latest(retained)[first.id] == first
    local_link = relation("describes", other, media, "org-b")
    local = retained + [local_link]
    outgoing = public_package(local, {obj.id: "public" for obj in local}, "org-b", "org-c")
    assert outgoing.objects == [other]


def test_m06_changed_bytes_with_shared_width():
    def record(org, content):
        digest = make("HashArtifact", org, **hash_fields(content))
        width = make("MetadataArtifact", org, metadata_type="image", key="width",
                     value=640, reliability="unchecked")
        media = make("MediaInstance", org, media_type="image")
        case = make("Case", org, name="Sample case")
        entries = [digest, width, media, case, relation("describes", digest, media, org),
                   relation("describes", width, media, org), relation("belongs-to", media, case, org)]
        return entries, (width, media, case)

    original, first_context = record("org-a", ORIGINAL)
    changed, second_context = record("org-b", MODIFIED)
    objects, count = receive(changed, export(original))
    assert count == 7
    expected = [first_context, second_context]
    result = page(objects, "org-b")
    hit, = result["items"]
    assert hit["rule"] == "exact-metadata" and result["total"] == 1
    assert {hit["left_id"], hit["right_id"]} == {width.id for width, _, _ in expected}
    for width, media, case in expected:
        paths = paths_for(hit, width)
        assert {p["media_instance_id"] for p in paths} == {media.id}
        assert {p.get("context_id") for p in paths} == {None, case.id}
    assert sorted(x.relation_type for x in objects if x.type == "Relation") == [
        "belongs-to"] * 2 + ["describes"] * 4
