"""Metadata-only append-only local audit records."""
import json
from pathlib import Path

def append(path, report):
    # Never serialize SQL, returned rows, credentials, or exception messages.
    record = {k: report[k] for k in ("query_sha256", "status", "attempts") if k in report}
    record["evidence_ids"] = [item["id"] for item in report.get("evidence", [])]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, sort_keys=True)+"\n")
