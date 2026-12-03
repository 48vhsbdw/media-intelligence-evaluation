from hashlib import md5, sha256

# Zwei kurze Bytefolgen stehen für die ursprüngliche und die veränderte Datei.
ORIGINAL = b"synthetic sample A"
MODIFIED = b"synthetic sample B"
EVENT_TIME = "2026-01-15T10:00:00Z"


def hash_fields(content=ORIGINAL):
    return {"algorithm": "sha256", "value": sha256(content).hexdigest(),
            "calculated_at": EVENT_TIME}


def observation_fields():
    return [
        ("HashArtifact", hash_fields(), "exact-hash"),
        ("MetadataArtifact", {"metadata_type": "image", "key": "width",
                              "value": 640, "reliability": "unchecked"}, "exact-metadata"),
        ("KeywordArtifact", {"source": "filename", "value": "sample"}, "exact-keyword"),
        ("HostingReference", {"resource": "https://example.invalid/a",
                              "observed_at": EVENT_TIME}, "exact-resource"),
    ]


def differing_observations():
    return [
        ("HashArtifact", hash_fields(MODIFIED)),
        ("HashArtifact", {"algorithm": "md5", "value": md5(ORIGINAL).hexdigest(),
                          "calculated_at": EVENT_TIME}),
        ("MetadataArtifact", {"metadata_type": "image", "key": "height",
                              "value": 640, "reliability": "unchecked"}),
        ("KeywordArtifact", {"source": "tag", "value": "sample"}),
        ("HostingReference", {"resource": "https://example.invalid/A", "observed_at": EVENT_TIME}),
    ]
