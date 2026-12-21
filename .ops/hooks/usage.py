"""Read a Codex JSONL transcript and emit cumulative usage without copying prose."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


KEYS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens", "total_tokens")


def summarize(transcript: Path) -> dict:
    samples = {}
    usage = None
    last = None
    count = 0
    with transcript.open(encoding="utf-8") as entries:
        for line in entries:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            data = event.get("payload")
            if not isinstance(data, dict):
                continue
            if event.get("type") == "turn_context":
                observed = data.get("model")
                if isinstance(observed, str):
                    samples["model"] = observed
                if isinstance(data.get("effort"), str):
                    samples["reasoning_effort"] = data["effort"]
            if event.get("type") != "event_msg" or data.get("type") != "token_count":
                continue
            count += 1
            info = data.get("info")
            if isinstance(info, dict) and isinstance(info.get("total_token_usage"), dict):
                usage = {key: info["total_token_usage"].get(key) for key in KEYS}
                samples["observed_context_window"] = info.get("model_context_window")
            limits = data.get("rate_limits")
            if isinstance(limits, dict):
                last = {}
                for group in ("primary", "secondary"):
                    if isinstance(limits.get(group), dict):
                        last[group] = {key:limits[group].get(key) for key in ("used_percent","window_minutes","resets_at")}
    return samples | {"token_count_rows": count, "cumulative_tokens": usage, "latest_limits": last}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.transcript), indent=2))


if __name__ == "__main__":
    main()
