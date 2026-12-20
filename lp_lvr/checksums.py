"""Committed checksums: written once, compared ever after."""
import hashlib
import json


def record(path, text):
    """Write the file if it is missing, stop if it exists and differs. Delete it on purpose to record anew."""
    if not path.exists():
        path.write_text(text, newline="\n")
    elif path.read_text() != text:
        raise SystemExit(f"data differs from the committed {path.name}")


def json_digest(path):
    """SHA-256 of a JSON file's content, whatever its key order and spacing."""
    return hashlib.sha256(json.dumps(json.loads(path.read_text()), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
