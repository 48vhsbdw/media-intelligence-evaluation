"""Comparison of the own model with a STIX 2.1 base profile (C01 to C09).

Each test asks the same question of both representations. The own model is checked with the
reference implementation. The STIX side uses the plain objects from stix_mapping. The
classification describes the STIX base profile: direct, convention or not-expressible.
"""
import json
import os
from hashlib import md5, sha256
from pathlib import Path

import pytest

from media_intelligence.core import (context_paths, correlation_page, create, import_package,
                                     new_version, public_package, visible)
from media_intelligence.models import CreateRequest, VersionRequest
from sample_data import EVENT_TIME, ORIGINAL, hash_fields
from stix_mapping import (SECOND_VERSION, THIRD_VERSION, file_object, grouping, groupings_of,
                          has_empty_list, identity, implicit_matches, marking, observation,
                          relationship)
from stix_mapping import new_version as new_stix_version

SHARED = b"synthetic sample 1"


def make(kind, org="org-a", **fields):
    return create(CreateRequest(type=kind, data=fields), org)


def link(kind, source, target, org="org-a"):
    return make("Relation", org, relation_type=kind, source={"id": source.id},
                target={"id": target.id})


def revise(objects, obj, **changes):
    return new_version(objects, obj.id, VersionRequest(expected_version=obj.version, changes=changes), obj.created_by)


def contexts(objects, artifact, org="org-a"):
    """Context ids reachable from an observation in the local view of an organization."""
    paths = context_paths(artifact.id, visible(objects, org))
    return {path["context_id"] for path in paths if "context_id" in path}


def pairs(objects, org="org-a"):
    return [{hit["left_id"], hit["right_id"]} for hit in correlation_page(objects, org, 0, 100)["items"]]


def share(objects, provider, recipient, private=()):
    visibility = {obj.id: "public" for obj in objects if obj.id not in private}
    return public_package(objects, visibility, provider, recipient)


def receive(existing, package):
    return import_package(existing, package, package.sender, package.recipient, {package.sender})[0]


def record(test_id, case, question, own_model, stix, classification):
    """Append one comparison result to the report named in COMPARISON_REPORT."""
    assert classification in {"direct", "convention", "not-expressible"}
    path = os.environ.get("COMPARISON_REPORT")
    if not path:
        return
    path = Path(path)
    results = json.loads(path.read_text()) if path.exists() else []
    results.append({"id": test_id, "case": case, "question": question, "own_model": own_model,
                    "stix": stix, "classification": classification})
    path.write_text(json.dumps(results, indent=2) + "\n")


def test_c01_descriptions_of_one_file():
    sha, md = sha256(ORIGINAL).hexdigest(), md5(ORIGINAL).hexdigest()
    first = make("HashArtifact", **hash_fields())
    second = make("HashArtifact", algorithm="md5", value=md, calculated_at=EVENT_TIME)
    name = make("KeywordArtifact", source="filename", value="sample.jpg")
    media = make("MediaInstance", media_type="image")
    objects = [first, second, name, media] + [link("describes", x, media) for x in (first, second, name)]
    view = visible(objects, "org-a")
    reached = {path["media_instance_id"] for x in (first, second, name) for path in context_paths(x.id, view)}
    assert reached == {media.id}

    combined = file_object({"MD5": md, "SHA-256": sha}, name="sample.jpg")
    separate = [file_object({"MD5": md}), file_object({"SHA-256": sha}), file_object(name="sample.jpg")]
    assert len({obj["id"] for obj in separate}) == 3
    assert combined["id"] not in {obj["id"] for obj in separate}
    record("C01", "1", "Can separate observations of MD5, SHA-256 and file name refer to the same file?",
           "Three separate observations describe one MediaInstance.",
           "Only a combined file object links the values. Separate observations yield three different file ids.",
           "convention")


def test_c02_independent_captures_stay_separate():
    first = make("HashArtifact", **hash_fields())
    second = make("HashArtifact", **hash_fields())
    other = make("HashArtifact", "org-b", **hash_fields())
    assert len({first.id, second.id, other.id}) == 3
    assert len(pairs([first, second, other])) == 3

    org_a, org_b = identity("org-a"), identity("org-b")
    sha = sha256(ORIGINAL).hexdigest()
    files = [file_object({"SHA-256": sha}) for _ in range(3)]
    captures = [observation(org_a, files[0]), observation(org_a, files[1]), observation(org_b, files[2])]
    assert len({obj["id"] for obj in files}) == 1
    assert len({obj["id"] for obj in captures}) == 3
    assert len(implicit_matches(captures)) == 3
    record("C02", "1, 3", "Do independent captures of the same bytes remain separate?",
           "Three HashArtifacts with own ids form three exact-hash pairs.",
           "Three observed-data objects with own ids reference one shared file object.",
           "direct")


def test_c03_creator_of_each_observation():
    other = make("HashArtifact", "org-b", **hash_fields())
    assert other.created_by == "org-b" and other.id.split(":")[1] == "org-b"

    org_b = identity("org-b")
    file = file_object({"SHA-256": sha256(ORIGINAL).hexdigest()})
    capture = observation(org_b, file)
    assert capture["created_by_ref"] == org_b["id"]
    assert "created_by_ref" not in file
    record("C03", "3", "Is the creator of each technical observation identifiable?",
           "Every artifact carries created_by and the organization namespace in its id.",
           "observed-data carries created_by_ref. The file object has no creator.",
           "direct")


def test_c04_match_with_different_hash_selection():
    sha, md = sha256(ORIGINAL).hexdigest(), md5(ORIGINAL).hexdigest()
    local = make("HashArtifact", **hash_fields())
    remote_md5 = make("HashArtifact", "org-b", algorithm="md5", value=md, calculated_at=EVENT_TIME)
    remote_sha = make("HashArtifact", "org-b", **hash_fields())
    result = correlation_page([local, remote_md5, remote_sha], "org-a", 0, 100)
    hit, = result["items"]
    assert {hit["left_id"], hit["right_id"]} == {local.id, remote_sha.id}
    assert (hit["rule"], hit["rule_version"]) == ("exact-hash", "1")

    org_a, org_b = identity("org-a"), identity("org-b")
    local_file = file_object({"SHA-256": sha})
    remote_file = file_object({"MD5": md, "SHA-256": sha})
    assert local_file["id"] != remote_file["id"]
    assert implicit_matches([observation(org_a, local_file), observation(org_b, remote_file)]) == []
    record("C04", "2, 3", "Is a match found when A records SHA-256 and B records MD5 and SHA-256?",
           "One exact-hash pair with rule version 1.",
           "Different file ids and no implicit match. A value comparison rule outside the identifier is needed.",
           "convention")


def test_c05_file_name_changes_the_identifier():
    sha = sha256(SHARED).hexdigest()
    local = make("HashArtifact", **hash_fields(SHARED))
    remote = make("HashArtifact", "org-b", **hash_fields(SHARED))
    name = make("KeywordArtifact", "org-b", source="filename", value="spur-07.jpg")
    media = make("MediaInstance", "org-b", media_type="image")
    objects = [local, remote, name, media, link("describes", remote, media, "org-b"),
               link("describes", name, media, "org-b")]
    assert pairs(objects) == [{local.id, remote.id}]

    org_a, org_b = identity("org-a"), identity("org-b")
    local_file = file_object({"SHA-256": sha})
    remote_file = file_object({"SHA-256": sha}, name="spur-07.jpg")
    assert local_file["id"] != remote_file["id"]
    assert implicit_matches([observation(org_a, local_file), observation(org_b, remote_file)]) == []
    record("C05", "three agencies", "Do A1 (hash) and B1 (hash and file name) share one file id?",
           "The file name is a separate KeywordArtifact. A1 and B1 form one exact-hash pair.",
           "The name contributes to the file id. The ids differ and no implicit match exists.",
           "convention")


def test_c06_series_statement_of_another_organization():
    local = make("HashArtifact", **hash_fields(SHARED))
    local_media = make("MediaInstance", media_type="image")
    local_objects = [local, local_media, link("describes", local, local_media)]
    remote = make("HashArtifact", "org-c", **hash_fields(SHARED))
    remote_media = make("MediaInstance", "org-c", media_type="image")
    series = make("Series", "org-c", name="C-S1", description="Synthetic media series")
    remote_objects = [remote, remote_media, series, link("describes", remote, remote_media, "org-c"),
                      link("instance-of", remote_media, series, "org-c")]
    objects = receive(local_objects, share(remote_objects, "org-c", "org-a"))
    assert pairs(objects) == [{local.id, remote.id}]
    assert contexts(objects, local) == set()
    assert contexts(objects, remote) == {series.id}

    org_a, org_c = identity("org-a"), identity("org-c")
    sha = sha256(SHARED).hexdigest()
    local_file, remote_file = file_object({"SHA-256": sha}), file_object({"SHA-256": sha})
    local_capture, remote_capture = observation(org_a, local_file), observation(org_c, remote_file)
    by_file = grouping(org_c, "C-S1", [remote_file])
    assert groupings_of([local_capture, by_file], local_file["id"]) == ["C-S1"]
    second_capture = observation(org_c, file_object({"MD5": md5(SHARED).hexdigest()}))
    by_observation = grouping(org_c, "C-S1", [remote_capture])
    assert groupings_of([by_observation], local_capture["id"]) == []
    assert groupings_of([by_observation], second_capture["id"]) == []
    record("C06", "three agencies", "Is C's series statement on C1 limited to C's media instance?",
           "The series is reachable only from C's observation. A's observation keeps its own context.",
           "A grouping of the file object also applies to A's observation. "
           "A grouping of observations stays with C but must list every observation of the medium.",
           "convention")


def test_c07_correct_and_reactivate_case_membership():
    first = make("HashArtifact", **hash_fields())
    other = make("HashArtifact", "org-b", **hash_fields())
    media = make("MediaInstance", media_type="image")
    case = make("Case", name="A-17")
    belongs = link("belongs-to", media, case)
    objects = [first, other, media, case, link("describes", first, media), belongs]
    inactive = revise(objects, belongs, status="inactive")
    active = revise(objects + [inactive], inactive, status="active")
    assert contexts(objects + [inactive], first) == set()
    assert contexts(objects + [inactive, active], first) == {case.id}
    assert pairs(objects + [inactive, active]) == [{first.id, other.id}]

    org_a, org_b = identity("org-a"), identity("org-b")
    file = file_object({"SHA-256": sha256(ORIGINAL).hexdigest()})
    captures = [observation(org_a, file), observation(org_b, file)]
    case_group = grouping(org_a, "A-17", [file])
    assert has_empty_list(new_stix_version(case_group, SECOND_VERSION, object_refs=[]))
    membership = relationship(org_a, "belongs-to", file, case_group)
    revoked = new_stix_version(membership, SECOND_VERSION, revoked=True)
    with pytest.raises(ValueError):
        new_stix_version(revoked, THIRD_VERSION, revoked=False)
    stopped = new_stix_version(membership, SECOND_VERSION, stop_time=SECOND_VERSION)
    resumed = new_stix_version(stopped, THIRD_VERSION, stop_time=None)
    assert "stop_time" not in resumed
    assert len(implicit_matches(captures + [revoked])) == 1
    record("C07", "4", "Can a case membership be corrected and reactivated while the match persists?",
           "Versions 1 to 3 of one relation with status active, inactive and active. The pair persists.",
           "Removing the last grouping member leaves a prohibited empty list. Revocation is permanent. "
           "stop_time allows a later version but states a time of validity, not a correction. "
           "The shared file reference persists.",
           "convention")


def test_c08_visibility_change():
    first = make("HashArtifact", **hash_fields())
    assert share([first], "org-a", "org-b").objects == [first]
    assert share([first], "org-a", "org-b", private={first.id}).objects == []
    assert "visibility" not in first.model_dump()

    org_a = identity("org-a")
    shared, withheld = marking("share with partners"), marking("do not share")
    capture = observation(org_a, file_object({"SHA-256": sha256(ORIGINAL).hexdigest()}))
    capture["object_marking_refs"] = [shared["id"]]
    restricted = new_stix_version(capture, SECOND_VERSION, object_marking_refs=[withheld["id"]])
    assert restricted["id"] == capture["id"] and restricted["modified"] != capture["modified"]
    record("C08", "4", "Does a change of visibility create a new version that is transmitted?",
           "No. Visibility is a local status outside the publication.",
           "Yes. A marking is part of the object, its change is a new version and travels with the object. "
           "Withholding objects from a feed lies outside the data model.",
           "convention")


def test_c09_share_observation_keep_case_private():
    first = make("HashArtifact", **hash_fields())
    media = make("MediaInstance", media_type="image")
    case = make("Case", name="C-31")
    describes, belongs = link("describes", first, media), link("belongs-to", media, case)
    package = share([first, media, case, describes, belongs], "org-a", "org-b", private={case.id})
    assert {obj.id for obj in package.objects} == {first.id, media.id, describes.id}

    org_a = identity("org-a")
    file = file_object({"SHA-256": sha256(ORIGINAL).hexdigest()})
    capture = observation(org_a, file)
    case_group = grouping(org_a, "C-31", [file])
    bundle = [org_a, capture, file]
    assert all(case_group["id"] not in json.dumps(obj) for obj in bundle)
    record("C09", "three agencies", "Can an observation be shared while its case stays private?",
           "The package contains observation, media instance and describes, but not case and membership.",
           "The producer omits the grouping from the bundle. No shared object references it.",
           "direct")
