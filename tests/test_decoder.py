import json
from unittest.mock import patch

import pytest

from media_intelligence.pull import PullError, fetch_public


def test_d01_reader_rejects_invalid_responses():
    package = {"profile": "media-intelligence", "schema_version": "2.0",
               "package_id": "00000000-0000-4000-8000-000000000003",
               "created_at": "2026-01-15T10:00:00Z",
               "sender": "org-a", "recipient": "org-b", "objects": []}
    # Nur die eingehenden Bytes sind vorgegeben. Der Paketleser validiert sie selbst.
    with patch("media_intelligence.pull.HTTPConnection") as connection:
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(package).encode()
        parsed = fetch_public("http://provider.invalid", "synthetic")
        assert parsed.model_dump(mode="json") == package
        for invalid in [{**package, "schema_version": "2.1"}, {**package, "unknown_field": 1},
                        {key: value for key, value in package.items() if key != "sender"}]:
            response.read.return_value = json.dumps(invalid).encode()
            with pytest.raises(PullError, match="does not satisfy the profile"):
                fetch_public("http://provider.invalid", "synthetic")
