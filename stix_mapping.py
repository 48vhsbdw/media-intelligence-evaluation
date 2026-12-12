"""A minimal STIX 2.1 profile for comparing the synthetic cases.

All objects are plain dicts. Section numbers refer to the STIX 2.1 specification.
The profile uses standard STIX objects only and checks just the rules the comparison relies on.
"""
import json
from uuid import UUID, uuid4, uuid5

# Namespace for deterministic SCO identifiers (section 2.9).
SCO_NAMESPACE = UUID("00abedb4-aa42-466c-9c01-fed23315a9b7")
# Only the first available hash of this list contributes to a file id (section 6.7).
HASH_PREFERENCE = ["MD5", "SHA-1", "SHA-256", "SHA-512"]

FIRST_VERSION = "2026-01-15T10:00:00.000Z"
SECOND_VERSION = "2026-01-16T10:00:00.000Z"
THIRD_VERSION = "2026-01-17T10:00:00.000Z"


def sco_id(kind, contributing):
    """Deterministic SCO identifier from the ID contributing properties (section 2.9)."""
    name = json.dumps(contributing, sort_keys=True, separators=(",", ":"))
    return f"{kind}--{uuid5(SCO_NAMESPACE, name)}"


def file_object(hashes=None, name=None):
    """File SCO without creator and versions (sections 3.2 and 6.7)."""
    obj = {"type": "file", "spec_version": "2.1"}
    contributing = {}
    if hashes:
        preferred = next(algorithm for algorithm in HASH_PREFERENCE if algorithm in hashes)
        contributing["hashes"] = {preferred: hashes[preferred]}
        obj["hashes"] = dict(hashes)
    if name is not None:
        contributing["name"] = name
        obj["name"] = name
    obj["id"] = sco_id("file", contributing)
    return obj


def identity(name):
    """Organization that creates objects (section 3.5)."""
    return {"type": "identity", "spec_version": "2.1", "id": f"identity--{uuid4()}",
            "created": FIRST_VERSION, "modified": FIRST_VERSION,
            "name": name, "identity_class": "organization"}


def domain_object(kind, creator, **properties):
    """SDO or SRO with a random id and versioning properties (section 3.6)."""
    return {"type": kind, "spec_version": "2.1", "id": f"{kind}--{uuid4()}",
            "created_by_ref": creator["id"], "created": FIRST_VERSION,
            "modified": FIRST_VERSION, **properties}


def observation(creator, sco):
    """One observation of one SCO (section 4.14)."""
    return domain_object("observed-data", creator, first_observed=FIRST_VERSION,
                         last_observed=FIRST_VERSION, number_observed=1,
                         object_refs=[sco["id"]])


def grouping(creator, name, members):
    """Case or series as a grouping with its members in object_refs (section 4.4)."""
    return domain_object("grouping", creator, name=name, context="unspecified",
                         object_refs=[member["id"] for member in members])


def relationship(creator, relationship_type, source, target):
    """Relationship with a user-defined type (section 5.1)."""
    return domain_object("relationship", creator, relationship_type=relationship_type,
                         source_ref=source["id"], target_ref=target["id"])


def marking(name):
    """Marking definition as handling guidance (section 7.2)."""
    return {"type": "marking-definition", "spec_version": "2.1",
            "id": f"marking-definition--{uuid4()}", "created": FIRST_VERSION, "name": name}


def new_version(obj, modified, **changes):
    """Next version of an object; a change to None removes the property (section 3.6)."""
    if obj.get("revoked"):
        raise ValueError("A revoked object must not get a later version")
    if modified <= obj["modified"]:
        raise ValueError("A new version needs a later modified timestamp")
    version = {**obj, **changes, "modified": modified}
    return {key: value for key, value in version.items() if value is not None}


def has_empty_list(obj):
    """Empty lists are prohibited in STIX (section 2.12)."""
    return any(value == [] for value in obj.values())


def current(objects):
    """Latest version of every object; SCOs have only one version."""
    latest = {}
    for obj in objects:
        known = latest.get(obj["id"])
        if known is None or obj.get("modified", "") > known.get("modified", ""):
            latest[obj["id"]] = obj
    return {key: obj for key, obj in latest.items() if not obj.get("revoked")}


def implicit_matches(objects):
    """Pairs of observations that reference the same SCO identifier."""
    observations = [obj for obj in current(objects).values() if obj["type"] == "observed-data"]
    pairs = []
    for index, left in enumerate(observations):
        for right in observations[index + 1:]:
            if set(left["object_refs"]) & set(right["object_refs"]):
                pairs.append({left["id"], right["id"]})
    return pairs


def groupings_of(objects, object_id):
    """Names of the current groupings that reference an object."""
    return sorted(obj["name"] for obj in current(objects).values()
                  if obj["type"] == "grouping" and object_id in obj["object_refs"])
