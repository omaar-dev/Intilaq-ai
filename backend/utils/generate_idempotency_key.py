import hashlib
import json


def generate_idempotency_key(data: dict) -> str:
    canonical_data = json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(
        canonical_data.encode("utf-8")
    ).hexdigest()