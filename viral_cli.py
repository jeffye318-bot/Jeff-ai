#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any


DEFAULT_ENV_PATH = Path(".env")
DEFAULT_BASE_URL = "https://viral.app/api/v1"


class ViralConfigError(RuntimeError):
    pass


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'").strip('"'))


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ViralConfigError(f"Missing required environment variable: {name}")
    return value


def request_json(
    path: str,
    api_key: str,
    query_params: dict[str, Any] | None = None,
    base_url: str | None = None,
) -> Any:
    base = (base_url or os.environ.get("VIRAL_API_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    suffix = path if path.startswith("/") else f"/{path}"
    query = urllib.parse.urlencode(query_params or {}, doseq=True)
    url = f"{base}{suffix}"
    if query:
        url = f"{url}?{query}"

    command = [
        "curl",
        "--silent",
        "--show-error",
        "--fail",
        "-H",
        "Accept: application/json",
        "-H",
        f"x-api-key: {api_key}",
        url,
    ]
    completed = subprocess.run(command, check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))


def get_api_context(env_file: Path) -> tuple[str, str]:
    load_dotenv(env_file)
    api_key = require_env("VIRAL_API_KEY")
    base_url = os.environ.get("VIRAL_API_BASE_URL", DEFAULT_BASE_URL)
    return api_key, base_url


def cmd_get(args: argparse.Namespace) -> int:
    api_key, base_url = get_api_context(Path(args.env_file))
    query_params = {}
    for item in args.query or []:
        key, value = item.split("=", 1)
        query_params[key] = value
    data = request_json(args.path, api_key, query_params, base_url)
    print_json(data)
    return 0


def cmd_check_auth(args: argparse.Namespace) -> int:
    api_key, base_url = get_api_context(Path(args.env_file))
    last_error: str | None = None
    for path in ["/me", "/accounts", "/campaigns", "/creators"]:
        try:
            data = request_json(path, api_key, base_url=base_url)
            summary = {
                "ok": True,
                "path": path,
                "base_url": base_url,
                "top_level_type": type(data).__name__,
            }
            if isinstance(data, dict):
                summary["keys"] = sorted(list(data.keys()))[:15]
            elif isinstance(data, list):
                summary["items"] = len(data)
            print_json(summary)
            return 0
        except subprocess.CalledProcessError as error:
            body = error.stderr.strip() or error.stdout.strip()
            last_error = f"{path}: {body}"
    print(last_error or "Unable to reach a known endpoint.", file=sys.stderr)
    return 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lightweight viral.app CLI for reusable local querying."
    )
    parser.add_argument(
        "--env-file",
        default=str(DEFAULT_ENV_PATH),
        help="Path to the .env file with viral.app credentials.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser(
        "check-auth",
        help="Try a few common endpoints to validate the API key.",
    )
    check_parser.set_defaults(func=cmd_check_auth)

    get_parser = subparsers.add_parser(
        "get",
        help="Run a GET request against a viral.app API path.",
    )
    get_parser.add_argument("path", help="API path such as /accounts or /campaigns.")
    get_parser.add_argument(
        "--query",
        action="append",
        help="Query-string parameter in key=value format. Repeat as needed.",
    )
    get_parser.set_defaults(func=cmd_get)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except ViralConfigError as error:
        print(str(error), file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as error:
        body = error.stderr.strip() or error.stdout.strip()
        print(f"Request failed: {body}", file=sys.stderr)
        return 3
    except json.JSONDecodeError as error:
        print(f"Response was not valid JSON: {error}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
