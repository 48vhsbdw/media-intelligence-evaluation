"""Fachliche Antworten aus dem bei C sichtbaren Objektbestand und seinen Treffern."""


def interpret(objects, hits, hidden_ids, digest):
    by_id = {obj["id"]: obj for obj in objects}
    descriptions = {}
    for obj in objects:
        if obj["type"] == "Relation" and obj["relation_type"] == "describes" and obj["status"] == "active":
            descriptions.setdefault(obj["source"]["id"], set()).add(obj["target"]["id"])

    hashes = [obj for obj in objects if obj["type"] == "HashArtifact"
              and obj["algorithm"] == "sha256" and obj["value"] == digest]
    hints = [obj for obj in objects if obj["type"] == "KeywordArtifact" and obj["source"] == "filename"]
    filenames = {}
    for observation in hashes:
        media_ids = descriptions.get(observation["id"], set())
        filenames[observation["created_by"]] = sorted(
            hint["value"] for hint in hints if descriptions.get(hint["id"], set()) & media_ids
        )
    memberships = [obj for obj in objects if obj["type"] == "Relation"
                   and obj["relation_type"] == "belongs-to" and obj["status"] == "active"]
    cases_by_hash = {}
    for observation in hashes:
        media_ids = descriptions.get(observation["id"], set())
        cases_by_hash[observation["created_by"]] = sorted(
            by_id[edge["target"]["id"]]["name"]
            for edge in memberships if edge["source"]["id"] in media_ids
        )
    pairs = []
    paths = []
    for hit in hits:
        origins = []
        for side in ("left", "right"):
            origin = by_id[hit[side + "_id"]]["created_by"]
            origins.append(origin)
            for path in hit[side + "_contexts"]:
                if "context_id" in path:
                    paths.append([origin, by_id[path["context_id"]]["name"]])
        pairs.append([hit["rule"], *sorted(origins)])
    return {
        "hash_origins": sorted(obj["created_by"] for obj in hashes),
        "filenames_by_hash_origin": filenames,
        "cases_by_hash_origin": cases_by_hash,
        "visible_cases": sorted(obj["name"] for obj in objects if obj["type"] == "Case"),
        "matches": sorted(pairs),
        "case_paths": sorted(paths),
        "hidden_objects_visible": sorted(hidden_ids.intersection(by_id)),
    }
