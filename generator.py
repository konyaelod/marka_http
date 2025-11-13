#!/usr/bin/env python3
"""
generate_test_requests.py

Generates test request files in a queue directory.
Writes each request to a .part file then atomically renames to .json.

Usage:
    python generate_test_requests.py
    python generate_test_requests.py --dir "C:\temp\queue" --count 150
"""
import os
import json
import uuid
import random
import argparse
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DIR = Path(r"C:\Sarzs_Logs\request_type\start\queue")
DEFAULT_COUNT = 50
PROD_LINES = ["LineA", "LineB", "LineC", "LineD"]

def make_request_obj(index):
    # Generate a base time (now), then offset by random days and hours for each request
    base_time = datetime.now(timezone.utc)
    # Offset: up to 30 days back, and up to 23 hours forward/back
    day_offset = random.randint(-30, 0)
    hour_offset = random.randint(0, 23)
    req_time = base_time + timedelta(days=day_offset, hours=hour_offset)
    ts = req_time.isoformat(timespec="seconds").replace("+00:00", "Z")
    req_id = f"req-{req_time.strftime('%Y%m%dT%H%M%S')}-{index}-{uuid.uuid4().hex[:6]}"
    obj = {
        "id": req_id,
        "timeStamp": ts,
        "prodLine": random.choice(PROD_LINES),
        "speed": random.randint(50, 200),
        "meta": {
            "source": "test-generator",
            "index": index
        }
    }
    return obj
from datetime import timedelta

def write_atomic_json(target_dir: Path, obj: dict, index: int):
    target_dir.mkdir(parents=True, exist_ok=True)
    base_name = f"req_{obj['id']}"
    part_path = target_dir / (base_name + ".json.part")
    final_path = target_dir / (base_name + ".json")

    # Write to .part
    with open(part_path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())

    # Atomic replace (on same filesystem)
    try:
        os.replace(str(part_path), str(final_path))
    except Exception as e:
        # If rename fails, attempt to remove part file and raise
        try:
            if part_path.exists():
                part_path.unlink()
        except:
            pass
        raise

def generate(dir_path: Path, count: int):
    created = []
    for i in range(1, count + 1):
        obj = make_request_obj(i)
        write_atomic_json(dir_path, obj, i)
        created.append(obj["id"])
    return created

def parse_args():
    p = argparse.ArgumentParser(description="Generate test request .json files (atomic write via .part -> .json)")
    p.add_argument("--dir", "-d", default=str(DEFAULT_DIR), help="Queue directory to create files in")
    p.add_argument("--count", "-n", type=int, default=DEFAULT_COUNT, help="Number of request files to create")
    return p.parse_args()

def main():
    args = parse_args()
    qdir = Path(args.dir)
    count = args.count if args.count > 0 else DEFAULT_COUNT

    print(f"Generating {count} request files in: {qdir}")
    created_ids = generate(qdir, count)
    print(f"Created {len(created_ids)} files.")
    # Optionally print first/last few ids for verification
    if created_ids:
        print("First id:", created_ids[0])
        print("Last id :", created_ids[-1])

if __name__ == "__main__":
    main()