#!/usr/bin/env python3
"""
helper.py - File-queue HTTP sender helper (multi-type support)

Modifications:
- Temp folder organization changed to: <temp_dir>/YYYY/MM/DD/HH/<filename>
  (year / month / day / hour). Folder is derived from the file's mtime if available,
  otherwise current time is used.
- Cleanup of temp directories deletes files older than `max_day_temp` days
  and prunes empty directories.
- All moves to temp now use the new temp_dest_for_file helper.

Usage:
  python helper.py --config C:\Sarzs_Logs\request_type\helper.config.json
"""
import os
import sys
import time
import json
import requests
import traceback
from pathlib import Path
from datetime import datetime, timedelta
import argparse
import uuid
import re
import shutil

# ---------- Utility helpers ----------
def now_ts():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def log_to_file(path: Path, msg: str, also_print=True):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"[{now_ts()}] {msg}\n")
    except Exception:
        if also_print:
            print(f"[{now_ts()}] LOG FAIL: {msg}", file=sys.stderr)
    if also_print:
        print(f"[{now_ts()}] {msg}")

def safe_read_text(p: Path):
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return None

def list_files_sorted(dirpath: Path, pattern=None):
    files = []
    if not dirpath.exists():
        return files
    for p in dirpath.iterdir():
        if not p.is_file():
            continue
        if pattern and not p.match(pattern):
            continue
        files.append(p)
    files.sort(key=lambda p: p.stat().st_mtime)  # oldest first
    return files

def atomic_move(src: Path, dst: Path, logger=None):
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.replace(str(src), str(dst))
        return True
    except Exception as e:
        if logger:
            logger(f"atomic_move failed {src} -> {dst}: {e}")
        return False

# retry name helpers
RETRY_RE = re.compile(r"(.*?)(?:\.retry(\d+))?$")
def parse_retry_from_name(p: Path):
    m = RETRY_RE.match(p.name)
    if not m:
        return 0
    retry = m.group(2)
    return int(retry) if retry else 0

def increment_retry_name(p: Path):
    m = RETRY_RE.match(p.name)
    if not m:
        base = p.name
        return p.with_name(f"{base}.retry1")
    base = m.group(1)
    current = int(m.group(2)) if m.group(2) else 0
    return p.with_name(f"{base}.retry{current+1}")

# ---------- Temp folder organization helpers ----------
def temp_dest_for_file(temp_dir: Path, f: Path, use_mtime=True):
    """
    Return destination Path under temp_dir/YYYY/MM/DD/HH/<filename>.
    If use_mtime and file has mtime, folder is derived from that mtime.
    Otherwise current time is used.
    """
    ts = None
    # Try to extract timeStamp from file content
    try:
        with open(f, "r", encoding="utf-8") as fp:
            data = json.load(fp)
            if isinstance(data, dict) and "timeStamp" in data:
                # Parse ISO 8601 timestamp (with or without Z)
                tstr = data["timeStamp"].replace("Z", "+00:00")
                ts = datetime.fromisoformat(tstr)
    except Exception:
        pass
    # Fallback to mtime or now
    if ts is None:
        try:
            if use_mtime:
                ts = datetime.fromtimestamp(f.stat().st_mtime)
            else:
                ts = datetime.now()
        except Exception:
            ts = datetime.now()
    year = ts.strftime("%Y")
    month = ts.strftime("%m")
    day = ts.strftime("%d")
    hour = ts.strftime("%H")
    return temp_dir / year / month / day / hour / f.name

def cleanup_old_temp(temp_dir: Path, max_days: int, logger):
    """
    Delete files in temp_dir older than max_days, and remove empty directories.
    """
    if max_days is None or max_days <= 0:
        return
    cutoff = time.time() - (max_days * 86400)
    if not temp_dir.exists():
        return
    # Delete old files
    for p in temp_dir.rglob("*"):
        try:
            if p.is_file():
                if p.stat().st_mtime < cutoff:
                    try:
                        p.unlink()
                        logger(f"Deleted old temp file {p}")
                    except Exception as e:
                        logger(f"Failed to delete old temp file {p}: {e}")
        except Exception:
            # ignore inaccessible entries
            continue
    # Remove empty directories bottom-up
    for root, dirs, files in os.walk(str(temp_dir), topdown=False):
        try:
            if not os.listdir(root):
                try:
                    os.rmdir(root)
                    logger(f"Removed empty temp dir {root}")
                except Exception:
                    pass
        except Exception:
            pass

# ---------- Config loading (PyInstaller-friendly) ----------
def default_config_dict(base_dir: Path):
    return {
        "base_dir": str(base_dir),
        # type-specific dirs will be <base_dir>/<type>/<queue|processing|...>
        "poll_interval": 5,
        "queue_threshold": 100,
        "processing_max": 500,
        "batch_size": 50,
        "max_retries": 8,
        "stale_hours": 24,
        "http_timeout": 10,
        "lock_stale_seconds": 3600,
        "lock_file": str(base_dir / "logs" / "helper.lock"),
        # how many days to keep temp files before deletion
        "max_day_temp": 7,
        # "types" must be provided by the user; include an example empty mapping
        "types": {
            # "speed": {"bulk_url": "http://your-host/api/gyif/speed/bulk"},
        }
    }

def find_default_config_path(provided_config: str = None):
    # If provided via CLI, return that
    if provided_config:
        return Path(provided_config).expanduser().resolve()

    # If frozen (PyInstaller), prefer exe directory
    if getattr(sys, 'frozen', False):
        exe_dir = Path(sys.executable).parent
        cand = exe_dir / "helper.config.json"
        return cand

    # else try script directory
    script_dir = Path(__file__).resolve().parent
    cand = script_dir / "helper.config.json"
    if cand.exists():
        return cand

    # fallback: current working dir
    cwd_cand = Path.cwd() / "helper.config.json"
    return cwd_cand

def load_or_create_config(path: Path, logger):
    if path.exists():
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))
            logger(f"Loaded config from {path}")
            return cfg, path
        except Exception as e:
            logger(f"Failed to parse config {path}: {e}")
            raise
    else:
        # create with defaults in the same directory
        base_dir = path.parent
        cfg = default_config_dict(base_dir)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
            logger(f"No config found; wrote default config to {path}. Edit it and restart if you want different settings.")
            return cfg, path
        except Exception as e:
            logger(f"Failed to write default config to {path}: {e}")
            raise

# ---------- Single-instance lock ----------
def create_lock(lock_file: Path, logger, stale_seconds=3600):
    try:
        if lock_file.exists():
            age = time.time() - lock_file.stat().st_mtime
            if age < stale_seconds:
                logger(f"Lock exists and is recent ({age:.0f}s) - exiting")
                return False
            else:
                try:
                    lock_file.unlink()
                    logger(f"Removed stale lock file (age {age:.0f}s)")
                except Exception as e:
                    logger(f"Failed to remove stale lock file: {e}")
                    return False
        lock_file.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"pid": os.getpid(), "ts": now_ts()}))
        return True
    except Exception as e:
        logger(f"create_lock exception: {e}")
        return False

def remove_lock(lock_file: Path, logger):
    try:
        if lock_file.exists():
            lock_file.unlink()
            logger("Removed lock file")
    except Exception as e:
        logger(f"Failed to remove lock file: {e}")

# ---------- Core functions (queue/process/temp logic) ----------
def move_surplus_to_temp(src_dir: Path, temp_dir: Path, threshold: int, logger):
    files = list_files_sorted(src_dir)
    if len(files) <= threshold:
        return
    surplus = files[:len(files) - threshold]
    for f in surplus:
        dest = temp_dest_for_file(temp_dir, f, use_mtime=True)
        if atomic_move(f, dest, logger):
            logger(f"Moved surplus {f.name} -> temp ({dest.parent})")
        else:
            logger(f"Failed moving surplus {f.name} -> temp")

def cap_processing(processing_dir: Path, temp_dir: Path, max_count: int, logger):
    files = list_files_sorted(processing_dir)
    if len(files) <= max_count:
        return
    surplus = files[:len(files) - max_count]
    for f in surplus:
        dest = temp_dest_for_file(temp_dir, f, use_mtime=True)
        if atomic_move(f, dest, logger):
            logger(f"Moved processing-surplus {f.name} -> temp ({dest.parent})")
        else:
            logger(f"Failed moving processing-surplus {f.name} -> temp")

def take_all_queue_to_processing(queue_dir: Path, processing_dir: Path, logger):
    taken = []
    files = list_files_sorted(queue_dir)
    for f in files:
        if f.suffix == ".part" or f.name.endswith(".part"):
            continue
        dest = processing_dir / f.name
        if atomic_move(f, dest, logger):
            taken.append(dest)
        else:
            continue
    if taken:
        logger(f"Took {len(taken)} files from queue -> processing")
    return taken

def is_stale(p: Path, stale_hours: int):
    try:
        mtime = datetime.fromtimestamp(p.stat().st_mtime)
        return datetime.now() - mtime > timedelta(hours=stale_hours)
    except Exception:
        return False

def handle_stale_processing(processing_dir: Path, temp_dir: Path, stale_hours: int, logger):
    files = list_files_sorted(processing_dir)
    for p in files:
        if is_stale(p, stale_hours):
            dest = temp_dest_for_file(temp_dir, p, use_mtime=True)
            if atomic_move(p, dest, logger):
                logger(f"Moved stale processing file {p.name} -> temp ({dest.parent})")
            else:
                logger(f"Failed to move stale processing file {p.name}")

def build_payload_and_map(files):
    payload = []
    sources = []
    for f in files:
        txt = safe_read_text(f)
        if txt is None:
            continue
        txt = txt.strip()
        if not txt:
            continue
        try:
            obj = json.loads(txt)
            if isinstance(obj, list):
                for i, itm in enumerate(obj):
                    payload.append(itm)
                    sources.append((f, i))
            else:
                payload.append(obj)
                sources.append((f, 0))
        except json.JSONDecodeError:
            lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
            for i, ln in enumerate(lines):
                try:
                    itm = json.loads(ln)
                    payload.append(itm)
                    sources.append((f, i))
                except json.JSONDecodeError:
                    # treat file as malformed - signal by returning None
                    return None, None
    return payload, sources

def delete_files(files, logger):
    for f in files:
        try:
            if f.exists():
                f.unlink()
                logger(f"Deleted processed file {f.name}")
        except Exception as e:
            logger(f"Failed to delete processed file {f.name}: {e}")

def increment_retry_or_move(f: Path, processing_dir: Path, temp_dir: Path, max_retries: int, logger):
    retry = parse_retry_from_name(f)
    if retry + 1 > max_retries:
        dest = temp_dest_for_file(temp_dir, f, use_mtime=False)
        if atomic_move(f, dest, logger):
            logger(f"Max retries exceeded, moved {f.name} -> temp ({dest.parent})")
        else:
            logger(f"Failed to move max-retry file {f.name} -> temp")
    else:
        newp = increment_retry_name(f)
        try:
            # rename in-place within processing dir
            dest = processing_dir / newp.name
            os.replace(str(f), str(dest))
            logger(f"Incremented retry for {f.name} -> {newp.name}")
        except Exception as e:
            logger(f"Failed to increment retry for {f.name}: {e}")

def process_batches(processing_dir: Path, config: dict, logger):
    """
    processing_dir: Path for files to process
    config: dict containing per-type runtime settings:
      - bulk_url (str)
      - batch_size (int)
      - http_timeout (int)
      - temp_dir (Path)
      - max_retries (int)
      - processing_dir (Path)
      - poll_interval (int)
    logger: callable(msg)
    """
    files = list_files_sorted(processing_dir)
    if not files:
        return
    idx = 0
    while idx < len(files):
        batch_files = []
        batch_items = 0
        j = idx
        while j < len(files) and batch_items < config["batch_size"]:
            f = files[j]
            txt = safe_read_text(f)
            if txt is None:
                j += 1
                continue
            txt = txt.strip()
            if not txt:
                try:
                    f.unlink()
                    logger(f"Deleted empty file {f.name}")
                except Exception as e:
                    logger(f"Failed to delete empty file {f.name}: {e}")
                j += 1
                continue
            try:
                parsed = json.loads(txt)
                cnt = len(parsed) if isinstance(parsed, list) else 1
            except json.JSONDecodeError:
                cnt = len([ln for ln in txt.splitlines() if ln.strip()])
            if batch_items + cnt > config["batch_size"] and batch_items > 0:
                break
            batch_files.append(f)
            batch_items += cnt
            j += 1

        if not batch_files:
            if idx < len(files):
                batch_files = [files[idx]]
                j = idx + 1
            else:
                break

        payload, sources = build_payload_and_map(batch_files)
        if payload is None or len(payload) == 0:
            for p in batch_files:
                dest = temp_dest_for_file(config["temp_dir"], p, use_mtime=True)
                if atomic_move(p, dest, logger):
                    logger(f"Moved malformed or unreadable {p.name} -> temp ({dest.parent})")
                else:
                    logger(f"Failed moving malformed {p.name} -> temp")
            idx = j
            continue

        try:
            resp = requests.post(config["bulk_url"], json=payload, timeout=config["http_timeout"])
            if resp.status_code == 200:
                try:
                    resp_json = resp.json()
                except Exception:
                    resp_json = None
                # Response may be dict with 'results' or a list matching payload length
                if resp_json and isinstance(resp_json, dict) and "results" in resp_json:
                    results = resp_json.get("results", [])
                    if isinstance(results, list) and len(results) == len(payload):
                        file_success_map = {}
                        for (src_file, idx_within), result in zip(sources, results):
                            ok = result.get("status") in ("ok", "success", 200, "200", True)
                            file_success_map.setdefault(src_file, []).append(ok)
                        for src_file, flags in file_success_map.items():
                            if all(flags):
                                try:
                                    if src_file.exists():
                                        src_file.unlink()
                                        logger(f"Deleted processed file {src_file.name} (all items ok)")
                                except Exception as e:
                                    logger(f"Failed deleting {src_file.name}: {e}")
                            else:
                                increment_retry_or_move(src_file, config["processing_dir"], config["temp_dir"], config["max_retries"], logger)
                    else:
                        # Unknown response structure: treat whole batch as success (delete)
                        delete_files(batch_files, logger)
                elif resp_json and isinstance(resp_json, list) and len(resp_json) == len(payload):
                    file_success_map = {}
                    for (src_file, idx_within), result in zip(sources, resp_json):
                        ok = False
                        if isinstance(result, dict):
                            ok = result.get("status") in ("ok", "success", 200, "200", True)
                        elif isinstance(result, bool):
                            ok = result
                        file_success_map.setdefault(src_file, []).append(ok)
                    for src_file, flags in file_success_map.items():
                        if all(flags):
                            try:
                                if src_file.exists():
                                    src_file.unlink()
                                    logger(f"Deleted processed file {src_file.name} (all items ok)")
                            except Exception as e:
                                logger(f"Failed deleting {src_file.name}: {e}")
                        else:
                            increment_retry_or_move(src_file, config["processing_dir"], config["temp_dir"], config["max_retries"], logger)
                else:
                    # No structured response: delete files (we consider server accepted)
                    delete_files(batch_files, logger)
                    logger(f"Sent batch of {len(payload)} items successfully (200)")
            else:
                logger(f"HTTP error {resp.status_code}: {resp.text}")
                for p in batch_files:
                    increment_retry_or_move(p, config["processing_dir"], config["temp_dir"], config["max_retries"], logger)
                # Back off a bit on HTTP errors
                time.sleep(min(60, config["poll_interval"] * 2))
                return
        except Exception as e:
            logger(f"Exception during HTTP send: {traceback.format_exc()}")
            for p in batch_files:
                increment_retry_or_move(p, config["processing_dir"], config["temp_dir"], config["max_retries"], logger)
            time.sleep(min(60, config["poll_interval"] * 2))
            return

        idx = j

# ---------- Main ----------
def main():
    parser = argparse.ArgumentParser(description="File-queue HTTP sender helper (multi-type)")
    parser.add_argument("--config", "-c", help="Path to helper.config.json (optional)", default=None)
    args = parser.parse_args()

    default_config_path = find_default_config_path(args.config)
    # choose folder for default base dir (exe dir or script dir)
    if getattr(sys, 'frozen', False):
        base_dir = Path(sys.executable).parent
    else:
        base_dir = Path(__file__).resolve().parent

    # initialize a temporary logger to screen until we know error_log path
    temp_log_path = base_dir / "helper_tmp.log"
    def tmp_logger(m): log_to_file(temp_log_path, m)

    try:
        cfg, cfg_path = load_or_create_config(default_config_path, tmp_logger)
    except Exception as e:
        tmp_logger(f"Cannot load or create config: {e}")
        return

    # Resolve global base_dir from config (user specified)
    global_base_dir = Path(cfg.get("base_dir", str(base_dir)))
    # ensure base exists
    global_base_dir.mkdir(parents=True, exist_ok=True)

    # single global lock file (prevents multiple helper instances)
    lock_file = Path(cfg.get("lock_file", str(global_base_dir / "logs" / "helper.lock")))
    def global_logger(msg): log_to_file(global_base_dir / "logs" / "helper_global.log", msg)

    # create global lock
    if not create_lock(lock_file, global_logger, stale_seconds=cfg.get("lock_stale_seconds", 3600)):
        global_logger("Another helper seems to be running. Exiting.")
        return
    global_logger("Lock acquired, helper starting (multi-type)")

    # ensure types defined
    types_cfg = cfg.get("types", {})
    if not isinstance(types_cfg, dict) or len(types_cfg) == 0:
        global_logger("No types defined in config['types']. Exiting.")
        remove_lock(lock_file, global_logger)
        return

    # main loop: process each type sequentially
    try:
        while True:
            try:
                for type_name, type_entry in types_cfg.items():
                    try:
                        # per-type base and dirs
                        type_base = global_base_dir / type_name
                        queue_dir = type_base / "queue"
                        processing_dir = type_base / "processing"
                        temp_dir = type_base / "temp"
                        error_dir = type_base / "error"
                        log_dir = type_base / "logs"
                        error_log = log_dir / "http_sender_error.log"

                        # create dirs
                        for d in (queue_dir, processing_dir, temp_dir, error_dir, log_dir):
                            d.mkdir(parents=True, exist_ok=True)

                        # per-type logger
                        def make_logger(tn):
                            def l(msg):
                                log_to_file(type_base / "logs" / "http_sender_error.log", f"[{tn}] {msg}")
                            return l
                        logger = make_logger(type_name)

                        # per-type runtime config (Paths and values)
                        runtime_cfg = {
                            "queue_dir": queue_dir,
                            "processing_dir": processing_dir,
                            "temp_dir": temp_dir,
                            "error_dir": error_dir,
                            "log_dir": log_dir,
                            "error_log": error_log,
                            "lock_file": lock_file,
                            "bulk_url": type_entry.get("bulk_url") or cfg.get("bulk_url"),
                            "poll_interval": cfg.get("poll_interval", 5),
                            "queue_threshold": cfg.get("queue_threshold", 100),
                            "processing_max": cfg.get("processing_max", 500),
                            "batch_size": cfg.get("batch_size", 50),
                            "max_retries": cfg.get("max_retries", 8),
                            "stale_hours": cfg.get("stale_hours", 24),
                            "http_timeout": cfg.get("http_timeout", 10),
                            "max_day_temp": cfg.get("max_day_temp", 7)
                        }

                        # cleanup old temp files for this type
                        try:
                            cleanup_old_temp(runtime_cfg["temp_dir"], runtime_cfg["max_day_temp"], logger)
                        except Exception as e:
                            logger(f"cleanup_old_temp error: {e}")

                        # run the same sequence of operations for this type
                        move_surplus_to_temp(queue_dir, temp_dir, runtime_cfg["queue_threshold"], logger)
                        take_all_queue_to_processing(queue_dir, processing_dir, logger)
                        cap_processing(processing_dir, temp_dir, runtime_cfg["processing_max"], logger)
                        handle_stale_processing(processing_dir, temp_dir, runtime_cfg["stale_hours"], logger)

                        # if no bulk_url configured for this type, skip sending
                        if not runtime_cfg["bulk_url"]:
                            logger("No bulk_url configured for this type; skipping send.")
                            continue

                        # process batches for this type
                        # pass a dict that process_batches expects (with Paths)
                        per_type_cfg = {
                            "bulk_url": runtime_cfg["bulk_url"],
                            "batch_size": runtime_cfg["batch_size"],
                            "http_timeout": runtime_cfg["http_timeout"],
                            "temp_dir": runtime_cfg["temp_dir"],
                            "max_retries": runtime_cfg["max_retries"],
                            "processing_dir": runtime_cfg["processing_dir"],
                            "poll_interval": runtime_cfg["poll_interval"],
                        }
                        process_batches(processing_dir, per_type_cfg, logger)

                    except Exception as e:
                        global_logger(f"Error processing type '{type_name}': {traceback.format_exc()}")
                # end for types
            except Exception as e:
                global_logger(f"Unexpected error in main loop: {traceback.format_exc()}")
            time.sleep(cfg.get("poll_interval", 5))
    finally:
        remove_lock(lock_file, global_logger)
        global_logger("Helper exiting")

if __name__ == "__main__":
    main()