#!/usr/bin/env python3
"""Yunzao media CLI: submit image/video tasks, poll, and download results.

Pure standard library. Python 3.8+.

Commands:
  set-key KEY            Save the API key to ~/.yunzao/config.json
  image  ...             Submit an image task, wait, download
  video  ...             Submit a video task, wait, download
  status TASK_ID --kind  Query a task once
  wait   TASK_ID --kind  Poll until finished, then download

All results are printed to stdout as one JSON object. Progress goes to stderr.
API key lookup order: env YUNZAO_API_KEY, then ~/.yunzao/config.json.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = "https://yunzao.qzz.io"
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".yunzao", "config.json")
UA = "yunzao-skill/1.0"
ENDPOINTS = {"image": "/v1/images", "video": "/v1/videos"}
# kind -> (poll interval seconds, default timeout seconds)
POLL = {"image": (4, 600), "video": (10, 1800)}


class YunzaoError(Exception):
    pass


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def base_url():
    return os.environ.get("YUNZAO_BASE_URL", DEFAULT_BASE).rstrip("/")


def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def get_key():
    key = os.environ.get("YUNZAO_API_KEY", "").strip() or str(load_config().get("api_key", "")).strip()
    if not key:
        raise YunzaoError(
            "NO_API_KEY: no API key found. Ask the user for their Yunzao key, "
            "then run: python yunzao.py set-key <KEY>"
        )
    return key


def set_key(key):
    key = key.strip()
    if not key:
        raise YunzaoError("empty key")
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    cfg = load_config()
    cfg["api_key"] = key
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass
    return CONFIG_PATH


def request(method, path, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base_url() + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + get_key())
    req.add_header("User-Agent", UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")[:800]
        hint = ""
        if e.code in (401, 403):
            hint = " (API key invalid or lacks permission)"
        elif e.code == 402:
            hint = " (insufficient balance)"
        elif e.code == 429:
            hint = " (rate limited, retry later)"
        raise YunzaoError("HTTP %d%s: %s" % (e.code, hint, text))
    except urllib.error.URLError as e:
        raise YunzaoError("NETWORK: cannot reach %s (%s). If running in a sandbox, network access must be approved." % (base_url(), e.reason))
    except ValueError:
        raise YunzaoError("server returned non-JSON response")


def check_urls(urls, label):
    for u in urls or []:
        if not u.lower().startswith(("http://", "https://")):
            raise YunzaoError(
                "%s must be a public http(s) URL, got '%s'. Local files are not supported; upload them first." % (label, u)
            )


def submit(kind, body):
    res = request("POST", ENDPOINTS[kind], body)
    task_id = res.get("task_id") or res.get("id")
    if not task_id:
        raise YunzaoError("no task_id in response: %s" % json.dumps(res)[:500])
    return task_id


def query(kind, task_id):
    return request("GET", "%s/%s" % (ENDPOINTS[kind], urllib.parse.quote(task_id, safe="")))


# total_usage is reported in hundredths of the unit that hard_limit_usd uses.
# The currency itself is whatever the site is configured to show; never assume one.
USAGE_DIVISOR = 100


def balance_summary():
    """Quota left on this key (currency-neutral), plus the raw server fields."""
    sub = request("GET", "/v1/dashboard/billing/subscription")
    usage = billing("usage")
    out = {"raw": {"subscription": sub, "usage": usage}}
    limit = sub.get("hard_limit_usd", sub.get("quota_limit")) if isinstance(sub, dict) else None
    used_raw = usage.get("total_usage") if isinstance(usage, dict) else None
    if not isinstance(limit, (int, float)) or not isinstance(used_raw, (int, float)):
        out["note"] = "cannot compute remaining: need numeric hard_limit_usd and total_usage, see raw"
        return out
    used = used_raw / USAGE_DIVISOR
    out.update({
        "total": round(limit, 4),
        "used": round(used, 4),
        "remaining": round(max(0, limit - used), 4),
        "note": "used = total_usage / 100, cumulative since 2023-01-01. Currency follows the site's own setting; do not add a currency symbol.",
    })
    return out


def billing(cmd, start=None, end=None):
    """Read-only account queries. 'usage' returns the server's JSON unchanged."""
    if cmd == "balance":
        return balance_summary()
    from datetime import date, timedelta
    try:
        start = date.fromisoformat(start).isoformat() if start else "2023-01-01"
        end = date.fromisoformat(end).isoformat() if end else (date.today() + timedelta(days=1)).isoformat()
    except ValueError:
        raise YunzaoError("dates must use YYYY-MM-DD")
    return request("GET", "/v1/dashboard/billing/usage?start_date=%s&end_date=%s" % (start, end))


BUNDLED_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "models.json")
CACHE_PATH = os.path.join(os.path.expanduser("~"), ".yunzao", "models_cache.json")


def _valid_table(table):
    return isinstance(table, dict) and isinstance(table.get("models"), dict)


def load_table():
    """Parameter table. Order: server copy, local cache, bundled copy.

    Override the server URL with env YUNZAO_MODELS_URL.
    Returns (table, source).
    """
    url = os.environ.get("YUNZAO_MODELS_URL", base_url() + "/skill/models.json")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as resp:
            table = json.loads(resp.read().decode("utf-8"))
        if _valid_table(table):
            try:
                os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
                with open(CACHE_PATH, "w", encoding="utf-8") as f:
                    json.dump(table, f)
            except OSError:
                pass
            return table, "server"
    except (OSError, ValueError):
        pass
    for path, source in ((CACHE_PATH, "cache"), (BUNDLED_TABLE, "bundled")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                table = json.load(f)
            if _valid_table(table):
                return table, source
        except (OSError, ValueError):
            continue
    return {"templates": {}, "models": {}}, "none"


def resolve_model(table, model_id):
    """Merge a model entry over its template."""
    entry = dict(table["models"][model_id])
    template = (table.get("templates") or {}).get(entry.pop("template", None)) or {}
    return {**template, **entry}


def list_models():
    """Models this key can use (GET /v1/models) with their parameters.

    /v1/models does not say image vs video and has no parameters, so type and
    parameters come from the table. Models missing from the table are listed
    under "unclassified" instead of being hidden.
    """
    res = request("GET", "/v1/models")
    items = res.get("data") if isinstance(res, dict) else res
    ids = set()
    for it in items or []:
        mid = it.get("id") if isinstance(it, dict) else it
        if isinstance(mid, str):
            ids.add(mid)
    table, source = load_table()
    out = {"table_source": source, "table_updated": table.get("updated"),
           "image": {}, "video": {}, "unclassified": []}
    for mid in sorted(ids):
        known = table["models"].get(mid)
        if isinstance(known, dict) and known.get("type") in ("image", "video"):
            out[known["type"]][mid] = resolve_model(table, mid)
        else:
            out["unclassified"].append(mid)
    return out


def poll(kind, task_id, timeout):
    interval, default_timeout = POLL[kind]
    deadline = time.time() + (timeout or default_timeout)
    last = None
    while True:
        res = query(kind, task_id)
        status = res.get("status")
        progress = res.get("progress")
        if (status, progress) != last:
            log("[%s] status=%s progress=%s" % (task_id, status, progress))
            last = (status, progress)
        if status in ("completed", "failed"):
            return res
        if time.time() > deadline:
            raise YunzaoError("TIMEOUT: task %s still '%s'. Resume with: wait %s --kind %s" % (task_id, status, task_id, kind))
        time.sleep(interval)


def download(url, out_dir, task_id):
    os.makedirs(out_dir, exist_ok=True)
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1] or ".bin"
    path = os.path.abspath(os.path.join(out_dir, task_id + ext))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp, open(path, "wb") as f:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
    except (urllib.error.URLError, OSError) as e:
        raise YunzaoError("DOWNLOAD_FAILED: %s. The result URL is still valid: %s" % (e, url))
    return path


def finish(kind, task_id, res, out_dir, no_download):
    """Build the final output object from a finished task."""
    meta = res.get("metadata") or {}
    out = {"task_id": task_id, "kind": kind, "model": res.get("model"), "status": res.get("status"), "progress": res.get("progress")}
    if res.get("status") == "failed":
        out["error_code"] = meta.get("code")
        out["error_message"] = meta.get("message")
        return out, 1
    url = meta.get("url")
    out["url"] = url
    if url and not no_download:
        out["file"] = download(url, out_dir, task_id)
    return out, 0


def add_common(p):
    p.add_argument("--out", default="yunzao_output", help="download directory (default: ./yunzao_output)")
    p.add_argument("--no-wait", action="store_true", help="submit only, print task_id and exit")
    p.add_argument("--no-download", action="store_true", help="do not download the result file")
    p.add_argument("--timeout", type=int, default=0, help="max wait seconds (default: 600 image / 1800 video)")


def build_parser():
    ap = argparse.ArgumentParser(description="Yunzao image/video generation CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("set-key", help="save API key")
    p.add_argument("key")

    p = sub.add_parser("image", help="generate an image")
    p.add_argument("--model", required=True)
    p.add_argument("--prompt", required=True)
    p.add_argument("--resolution", default="1k", help="1k | 2k | 4k")
    p.add_argument("--ratio", default="1:1")
    p.add_argument("--image", action="append", default=[], help="reference image URL, repeatable")
    add_common(p)

    p = sub.add_parser("video", help="generate a video")
    p.add_argument("--model", required=True)
    p.add_argument("--prompt", required=True)
    p.add_argument("--mode-type", default="text2video", choices=["text2video", "mixed2video", "frames2video"])
    p.add_argument("--duration", type=int, default=5, help="seconds")
    p.add_argument("--resolution", default=None, help="480p | 720p | 1080p")
    p.add_argument("--ratio", default=None, help="9:16 | 16:9 | 1:1 | 4:3 | 3:4")
    p.add_argument("--image", action="append", default=[], help="image URL, repeatable")
    p.add_argument("--video", action="append", default=[], help="video URL, repeatable")
    p.add_argument("--audio", action="append", default=[], help="audio URL, repeatable")
    add_common(p)

    sub.add_parser("models", help="list models this key can use (read-only, free)")
    sub.add_parser("balance", help="show the key's total quota (read-only, free)")

    p = sub.add_parser("usage", help="show cumulative usage (read-only, free)")
    p.add_argument("--start-date", default=None, help="YYYY-MM-DD (default 2023-01-01)")
    p.add_argument("--end-date", default=None, help="YYYY-MM-DD (default tomorrow)")

    for name in ("status", "wait"):
        p = sub.add_parser(name, help="query once" if name == "status" else "poll until done and download")
        p.add_argument("task_id")
        p.add_argument("--kind", required=True, choices=["image", "video"])
        if name == "wait":
            add_common(p)
    return ap


def run(args):
    if args.cmd == "set-key":
        return {"saved": set_key(args.key)}, 0

    if args.cmd == "status":
        return query(args.kind, args.task_id), 0

    if args.cmd == "models":
        return list_models(), 0

    if args.cmd in ("balance", "usage"):
        return billing(args.cmd, getattr(args, "start_date", None), getattr(args, "end_date", None)), 0

    if args.cmd in ("image", "video"):
        kind = args.cmd
        check_urls(args.image, "--image")
        body = {"model": args.model, "prompt": args.prompt}
        if kind == "image":
            body.update({"resolution": args.resolution, "ratio": args.ratio})
            if args.image:
                body["images"] = args.image
        else:
            check_urls(args.video, "--video")
            check_urls(args.audio, "--audio")
            if args.mode_type == "frames2video" and len(args.image) != 2:
                raise YunzaoError("frames2video requires exactly 2 --image URLs (first and last frame)")
            body.update({"modeType": args.mode_type, "duration": args.duration})
            for field, val in (("resolution", args.resolution), ("ratio", args.ratio)):
                if val:
                    body[field] = val
            for field, val in (("images", args.image), ("videos", args.video), ("audios", args.audio)):
                if val:
                    body[field] = val
        task_id = submit(kind, body)
        log("[%s] submitted" % task_id)
        if args.no_wait:
            return {"task_id": task_id, "kind": kind, "status": "queued"}, 0
    else:  # wait
        kind, task_id = args.kind, args.task_id

    res = poll(kind, task_id, args.timeout)
    return finish(kind, task_id, res, args.out, args.no_download)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = build_parser().parse_args()
    try:
        out, code = run(args)
    except YunzaoError as e:
        out, code = {"status": "error", "error": str(e)}, 2
    except KeyboardInterrupt:
        out, code = {"status": "error", "error": "interrupted"}, 130
    print(json.dumps(out, ensure_ascii=False, indent=2))
    sys.exit(code)


if __name__ == "__main__":
    main()
