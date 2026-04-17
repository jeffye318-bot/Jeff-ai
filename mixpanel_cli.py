#!/usr/bin/env python3

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any


DEFAULT_ENV_PATH = Path(".env")
QUERY_API_BASE = "https://mixpanel.com/api/query"
EXPORT_API_URL = "https://data.mixpanel.com/api/2.0/export"


class MixpanelConfigError(RuntimeError):
    pass


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        os.environ.setdefault(key, value)


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise MixpanelConfigError(f"Missing required environment variable: {name}")
    return value


def build_auth_header(username: str, secret: str) -> str:
    token = base64.b64encode(f"{username}:{secret}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def request_text(url: str, headers: dict[str, str], params: dict[str, Any]) -> str:
    query = urllib.parse.urlencode(params, doseq=True)
    full_url = f"{url}?{query}" if query else url
    curl_command = ["curl", "--silent", "--show-error", "--fail"]
    insecure = os.environ.get("MIXPANEL_INSECURE_TLS", "").lower() in {
        "1",
        "true",
        "yes",
    }
    if insecure:
        curl_command.append("--insecure")
    for name, value in headers.items():
        curl_command.extend(["-H", f"{name}: {value}"])
    curl_command.append(full_url)
    completed = subprocess.run(
        curl_command,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout


def request_json(url: str, headers: dict[str, str], params: dict[str, Any]) -> Any:
    return json.loads(request_text(url, headers, params))


def parse_date(value: str) -> str:
    return dt.date.fromisoformat(value).isoformat()


def json_array(values: list[str]) -> str:
    return json.dumps(values, ensure_ascii=True)


def print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))


def get_common_context(env_path: Path) -> tuple[dict[str, str], str | None]:
    load_dotenv(env_path)
    secret = require_env("MIXPANEL_SECRET")
    username = os.environ.get("MIXPANEL_USERNAME", "").strip()
    # Legacy project secret auth uses the secret as the Basic Auth username
    # with an empty password. Service accounts provide both username + secret.
    if not username:
        username = secret
        secret = ""
    project_id = os.environ.get("MIXPANEL_PROJECT_ID")
    headers = {
        "Accept": "application/json",
        "Authorization": build_auth_header(username, secret),
    }
    return headers, project_id


def cmd_check_auth(args: argparse.Namespace) -> int:
    headers, project_id = get_common_context(Path(args.env_file))
    params: dict[str, Any] = {}
    if project_id:
        params["project_id"] = project_id
    data = request_json(f"{QUERY_API_BASE}/events/names", headers, params)
    summary = {
        "ok": True,
        "project_id": project_id,
        "event_count": len(data),
        "sample_events": data[:10],
    }
    print_json(summary)
    return 0


def cmd_events(args: argparse.Namespace) -> int:
    headers, project_id = get_common_context(Path(args.env_file))
    params: dict[str, Any] = {}
    if project_id:
        params["project_id"] = project_id
    data = request_json(f"{QUERY_API_BASE}/events/names", headers, params)
    print_json(data)
    return 0


def cmd_segmentation(args: argparse.Namespace) -> int:
    headers, project_id = get_common_context(Path(args.env_file))
    params: dict[str, Any] = {
        "event": json_array(args.event),
        "from_date": parse_date(args.from_date),
        "to_date": parse_date(args.to_date),
        "unit": args.unit,
        "type": args.type,
    }
    if args.where:
        params["where"] = args.where
    if args.on:
        params["on"] = args.on
    if args.limit is not None:
        params["limit"] = args.limit
    if project_id:
        params["project_id"] = project_id
    data = request_json(f"{QUERY_API_BASE}/segmentation", headers, params)
    print_json(data)
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    headers, _ = get_common_context(Path(args.env_file))
    params: dict[str, Any] = {
        "from_date": parse_date(args.from_date),
        "to_date": parse_date(args.to_date),
    }
    if args.event:
        params["event"] = json_array(args.event)
    if args.where:
        params["where"] = args.where
    raw_text = request_text(EXPORT_API_URL, headers, params)
    lines = [line for line in raw_text.splitlines() if line.strip()]
    if args.as_json:
        print_json([json.loads(line) for line in lines])
    else:
        print(raw_text.rstrip())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lightweight Mixpanel CLI for reusable local querying."
    )
    parser.add_argument(
        "--env-file",
        default=str(DEFAULT_ENV_PATH),
        help="Path to the .env file with Mixpanel credentials.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser(
        "check-auth", help="Validate credentials by listing event names."
    )
    check_parser.set_defaults(func=cmd_check_auth)

    events_parser = subparsers.add_parser(
        "events", help="Return the full event list payload from Mixpanel."
    )
    events_parser.set_defaults(func=cmd_events)

    segmentation_parser = subparsers.add_parser(
        "segmentation", help="Run a segmentation query for one or more events."
    )
    segmentation_parser.add_argument(
        "--event",
        action="append",
        required=True,
        help="Event name. Repeat the flag to include multiple events.",
    )
    segmentation_parser.add_argument("--from-date", required=True, help="YYYY-MM-DD")
    segmentation_parser.add_argument("--to-date", required=True, help="YYYY-MM-DD")
    segmentation_parser.add_argument(
        "--unit",
        default="day",
        choices=["hour", "day", "week", "month"],
        help="Time bucket for the trend.",
    )
    segmentation_parser.add_argument(
        "--type",
        default="general",
        choices=["general", "unique", "average", "sum"],
        help="Metric type for the segmentation query.",
    )
    segmentation_parser.add_argument(
        "--on",
        help="Optional segmentation expression, for example properties[\"country\"].",
    )
    segmentation_parser.add_argument(
        "--where",
        help="Optional Mixpanel where clause, for example properties[\"plan\"] == \"pro\".",
    )
    segmentation_parser.add_argument(
        "--limit", type=int, help="Optional series limit when using --on."
    )
    segmentation_parser.set_defaults(func=cmd_segmentation)

    export_parser = subparsers.add_parser(
        "export", help="Export raw event rows from the data export API."
    )
    export_parser.add_argument("--from-date", required=True, help="YYYY-MM-DD")
    export_parser.add_argument("--to-date", required=True, help="YYYY-MM-DD")
    export_parser.add_argument(
        "--event",
        action="append",
        help="Event name filter. Repeat the flag to include multiple events.",
    )
    export_parser.add_argument(
        "--where",
        help="Optional Mixpanel where clause for raw export filtering.",
    )
    export_parser.add_argument(
        "--as-json",
        action="store_true",
        help="Convert newline-delimited JSON into a JSON array for easier reading.",
    )
    export_parser.set_defaults(func=cmd_export)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except MixpanelConfigError as error:
        print(str(error), file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as error:
        body = error.stderr.strip() or error.stdout.strip()
        print(f"Request failed: {body}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
