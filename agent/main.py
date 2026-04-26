import json
import os
import socket
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib import error, request

if __package__ in (None, ""):
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from agent.collector import Collector
from agent.features import extract_features


DEFAULT_SERVER_URL = "http://127.0.0.1:5000"
DEFAULT_INTERVAL_SECONDS = 30


def get_runtime_root():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def load_local_config():
    config_path = get_runtime_root() / "agent_config.json"
    if not config_path.exists():
        return {}

    try:
        return json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def get_log_path():
    return get_runtime_root() / "agent.log"


def write_log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{timestamp} {message}"
    print(line)
    try:
        with get_log_path().open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass


def build_payload(collector, computer_id):
    data = collector.get_data()
    features = extract_features(data)
    return {
        "computer_id": computer_id,
        "features": features,
    }


def send_payload(server_url, payload):
    endpoint = f"{server_url.rstrip('/')}/api/ingest"
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    agent_token = os.getenv("SDS_AGENT_TOKEN", "").strip()
    if agent_token:
        headers["X-Agent-Token"] = agent_token
    http_request = request.Request(endpoint, data=body, headers=headers, method="POST")

    with request.urlopen(http_request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def check_server_health(server_url):
    endpoint = f"{server_url.rstrip('/')}/health"
    with request.urlopen(endpoint, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def main():
    config = load_local_config()
    collector = Collector()
    computer_id = os.getenv(
        "SDS_COMPUTER_ID",
        str(config.get("computer_id") or socket.gethostname()),
    )
    server_url = os.getenv(
        "SDS_SERVER_URL",
        str(config.get("server_url") or DEFAULT_SERVER_URL),
    )
    interval_seconds = int(
        os.getenv(
            "SDS_INTERVAL_SECONDS",
            str(config.get("interval_seconds") or DEFAULT_INTERVAL_SECONDS),
        )
    )
    agent_token = os.getenv(
        "SDS_AGENT_TOKEN",
        str(config.get("agent_token") or ""),
    ).strip()

    if agent_token and not os.getenv("SDS_AGENT_TOKEN"):
        os.environ["SDS_AGENT_TOKEN"] = agent_token

    write_log(f"[{computer_id}] agent started")
    write_log(f"[{computer_id}] server_url={server_url} interval={interval_seconds}s")

    if "127.0.0.1" in server_url or "localhost" in server_url:
        write_log(
            f"[{computer_id}] warning: server_url is {server_url}. "
            "On client systems this must point to the admin system IP or hostname."
        )

    try:
        health = check_server_health(server_url)
        write_log(f"[{computer_id}] connected to server: {health}")
    except (error.URLError, error.HTTPError, TimeoutError) as exc:
        write_log(f"[{computer_id}] health check failed: {exc}")

    while True:
        payload = build_payload(collector, computer_id)

        try:
            response = send_payload(server_url, payload)
            write_log(
                f"[{computer_id}] state={response.get('state')} "
                f"hour={response.get('hour_bucket')} "
                f"updated={response.get('last_updated')}"
            )
        except (error.URLError, error.HTTPError, TimeoutError) as exc:
            write_log(f"[{computer_id}] send failed: {exc}")
        except Exception as exc:
            write_log(f"[{computer_id}] unexpected error: {type(exc).__name__}: {exc}")
        finally:
            collector.reset()

        time.sleep(interval_seconds)


if __name__ == "__main__":
    main()
