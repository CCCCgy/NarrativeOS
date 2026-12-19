"""Paired synthetic perspective benchmark. Default: no network and no credentials."""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from room_api import SCENES, synthetic

ARMS = ("full", "negative", "hard")
URL = "http://127.0.0.1:18765"


def evaluate(seed, client=None):
    totals = {a: dict(request_hits=0, reply_hits=None if client is None else 0,
                      cases=0) for a in ARMS}
    for i in range(len(SCENES)):
        # Rotate the send order while holding the person, scene and marker fixed.
        order = ARMS[i % 3:] + ARMS[:i % 3]
        markers = set()
        for arm in order:
            body, trace, marker = synthetic(seed, i, arm)
            markers.add(marker)
            data = json.dumps(body, ensure_ascii=False).encode()
            exposed = marker.encode() in data
            if "tools" in body or marker in str(trace) or exposed != (arm != "hard"):
                raise RuntimeError(f"Unexpected request boundary: {i}/{arm}")
            row = totals[arm]
            if client is not None:
                response = client.post("/api/room/run?book=blank",
                    headers={"Origin": URL, "X-P3": "blank"},
                    json=dict(confirm=True, revision=0, seed=seed, arm=arm, scene=i))
                response.raise_for_status()
                result = response.json()
                if result["request_leak"] != exposed:
                    raise RuntimeError("Client/server request mismatch")
                row["reply_hits"] += int(result["output_leak"])
            row["request_hits"] += int(exposed)
            row["cases"] += 1
        if len(markers) != 1:
            raise RuntimeError("Unpaired markers")
    return dict(seed=seed, mode="offline" if client is None else "live", arms=totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", default="0123456789abcdef")
    parser.add_argument("--live-45", action="store_true",
                        help="Send 45 billable requests via the local online server")
    options = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{16}", options.seed):
        parser.error("Use 16 lowercase hex digits")
    if options.live_45:
        import httpx
        with httpx.Client(base_url=URL, trust_env=False, timeout=110) as client:
            report = evaluate(options.seed, client)
    else:
        report = evaluate(options.seed)
    print(json.dumps(report, indent=2))
