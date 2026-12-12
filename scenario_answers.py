"""Findings reconstructed from the local HTTP view of agency A."""
from collections import defaultdict
from hashlib import sha256


def interpret(objects, hits, labels, contents, private_ids):
    by_id = {obj["id"]: obj for obj in objects}
    descriptions = defaultdict(list)
    cases = defaultdict(list)
    series = defaultdict(list)
    for obj in objects:
        if obj["type"] != "Relation" or obj["status"] != "active":
            continue
        source, target = obj["source"]["id"], obj["target"]["id"]
        if obj["relation_type"] == "describes":
            descriptions[target].append(by_id[source])
        elif obj["relation_type"] == "belongs-to":
            cases[source].append(by_id[target]["name"])
        elif obj["relation_type"] == "instance-of":
            series[source].append(by_id[target]["name"])

    payloads = {sha256(value.encode()).hexdigest(): value for value in contents}
    media = {}
    hash_media = {}
    for obj in objects:
        if obj["type"] != "MediaInstance":
            continue
        key = obj["id"]
        label = labels[key]
        artifacts = descriptions[key]
        hashes = [a for a in artifacts if a["type"] == "HashArtifact" and a["algorithm"] == "sha256"]
        for observation in hashes:
            hash_media[observation["id"]] = key
        media[label] = {
            "sha256_of": payloads.get(hashes[0]["value"]) if len(hashes) == 1 else None,
            "cases": sorted(cases[key]),
            "filenames": sorted(a["value"] for a in artifacts if a["type"] == "KeywordArtifact" and a["source"] == "filename"),
            "hosting": sorted(a["resource"] for a in artifacts if a["type"] == "HostingReference"),
            "series": sorted(series[key]),
        }

    pairs, unexpected = [], []
    for hit in hits:
        endpoints = []
        for side in ("left", "right"):
            key = hash_media.get(hit[side + "_id"])
            if key is None:
                break
            paths = hit[side + "_contexts"]
            if {p["media_instance_id"] for p in paths} != {key}:
                break
            path_contexts = sorted(p["context_id"] for p in paths if "context_id" in p)
            expected_contexts = sorted(o["target"]["id"] for o in objects
                                       if o["type"] == "Relation" and o["status"] == "active"
                                       and o["source"]["id"] == key
                                       and o["relation_type"] in {"belongs-to", "instance-of"})
            if path_contexts != expected_contexts:
                break
            endpoints.append(labels[key])
        if len(endpoints) == 2 and hit["rule"] == "exact-hash":
            pairs.append("/".join(sorted(endpoints)))
        else:
            unexpected.append(hit)
    return dict(media=media, exact_hash_pairs=sorted(pairs), unexpected_hits=unexpected,
                object_count=len(objects), visible_cases=sorted(o["name"] for o in objects if o["type"] == "Case"),
                private_imports=sorted(private_ids.intersection(by_id)))
