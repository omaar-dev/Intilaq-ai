
#!/usr/bin/env python3
"""Intilaq AI Login Traffic Generator for Observability Demo."""

import argparse
import json
import os
import random
import statistics
import ssl
import time
import urllib.error
import urllib.request

from pathlib import Path


# --------------------------------------------------
# Configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOGIN_ENDPOINT = "/api/auth/login/"

NORMAL_WEIGHT = 3
ERROR_WEIGHT = 2
SLOW_WEIGHT = 1

INVALID_PASSWORD = "invalid-password-for-observability-test"


# --------------------------------------------------
# Environment
# --------------------------------------------------

def load_project_env():
    """Load required environment variables from project root .env."""

    env_file = PROJECT_ROOT / ".env"

    if not env_file.exists():
        return

    for line in env_file.read_text().splitlines():
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)

        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


load_project_env()

TEST_USER_EMAIL = os.getenv("TEST_USER_EMAIL")
TEST_USER_PASSWORD = os.getenv("TEST_USER_PASSWORD")


# --------------------------------------------------
# HTTP Request
# --------------------------------------------------

def hit(
    base_url,
    email,
    password,
    timeout=10.0,
    ssl_context=None,
):
    """Send one Login request and measure client-side latency."""

    url = f"{base_url.rstrip('/')}{LOGIN_ENDPOINT}"

    payload = {
        "email": email,
        "password": password,
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "IntilaqAI-TrafficGenerator/1.0",
        },
        method="POST",
    )

    start = time.monotonic()

    try:
        with urllib.request.urlopen(
            request,
            timeout=timeout,
            context=ssl_context,
        ) as response:
            status = response.status

    except urllib.error.HTTPError as exc:
        # HTTP errors are still valid HTTP responses.
        status = exc.code

    except urllib.error.URLError as exc:
        # Expose the actual connection/TLS failure.
        print(
            f"[Connection Error] "
            f"{type(exc.reason).__name__}: {exc.reason}"
        )
        status = None

    except TimeoutError as exc:
        print(f"[Timeout] {exc}")
        status = None

    except OSError as exc:
        print(
            f"[OS Error] "
            f"{type(exc).__name__}: {exc}"
        )
        status = None

    except Exception as exc:
        print(
            f"[Unexpected Error] "
            f"{type(exc).__name__}: {exc}"
        )
        status = None

    elapsed = time.monotonic() - start

    return LOGIN_ENDPOINT, status, elapsed


# --------------------------------------------------
# Traffic Profiles
# --------------------------------------------------

def pick_path(mode):
    """Select traffic profile."""

    if mode in ("normal", "errors", "slow"):
        return mode

    if mode == "incident":
        return random.choices(
            ["normal", "errors", "slow"],
            weights=[
                NORMAL_WEIGHT,
                ERROR_WEIGHT,
                SLOW_WEIGHT,
            ],
        )[0]

    raise ValueError(f"Unknown mode: {mode}")


# --------------------------------------------------
# Traffic Runner
# --------------------------------------------------

def run(
    mode,
    base_url,
    duration,
    rate,
    timeout,
    ssl_context,
):
    """Generate Login traffic and collect statistics."""

    end_time = time.monotonic() + duration if duration else None

    count = 0
    results = []

    print(f"Generating '{mode}' traffic against {base_url}")
    print(f"Endpoint : {LOGIN_ENDPOINT}")
    print(f"Rate     : {rate} req/sec (target)")
    print(f"Duration : {duration if duration else 'Until interrupted'}")
    print("-" * 50)

    try:
        while end_time is None or time.monotonic() < end_time:

            profile = pick_path(mode)

            if profile == "errors":
                password = INVALID_PASSWORD
            else:
                password = TEST_USER_PASSWORD

            path, status, elapsed = hit(
                base_url=base_url,
                email=TEST_USER_EMAIL,
                password=password,
                timeout=timeout,
                ssl_context=ssl_context,
            )

            count += 1
            results.append((status, elapsed))

            if (
                count % 5 == 0
                or status is None
                or (status and status >= 500)
            ):
                print(
                    f"[{count}] {path} -> {status} "
                    f"({elapsed:.2f}s) | profile={profile}"
                )

            # Slow profile changes client pacing only.
            # It does not generate server-side latency.
            if profile == "slow":
                time.sleep((1.0 / rate) * 3)
            else:
                time.sleep(1.0 / rate)

    except KeyboardInterrupt:
        print("\nStopped by user")

    print_summary(results, count)


# --------------------------------------------------
# Statistics
# --------------------------------------------------

def percentile(values, p):
    if not values:
        return 0.0

    ordered = sorted(values)
    index = round((len(ordered) - 1) * p / 100)

    return ordered[index]


def print_summary(results, count):
    latencies = [elapsed for _, elapsed in results]

    successful = sum(
        1 for status, _ in results
        if status is not None and 200 <= status < 300
    )

    client_errors = sum(
        1 for status, _ in results
        if status is not None and 400 <= status < 500
    )

    server_errors = sum(
        1 for status, _ in results
        if status is not None and 500 <= status < 600
    )

    connection_errors = sum(
        1 for status, _ in results
        if status is None
    )

    failed = count - successful

    print("\nTraffic Summary")
    print("=" * 50)
    print(f"Total Requests     : {count}")
    print(f"Successful (2xx)   : {successful}")
    print(f"Client Errors (4xx): {client_errors}")
    print(f"Server Errors (5xx): {server_errors}")
    print(f"Connection Errors  : {connection_errors}")
    print(f"Failed Requests    : {failed}")

    if count:
        print(f"Error Rate         : {failed / count * 100:.2f}%")

    if latencies:
        print(f"Average Latency    : {statistics.mean(latencies) * 1000:.2f} ms")
        print(f"P50 Latency        : {percentile(latencies, 50) * 1000:.2f} ms")
        print(f"P95 Latency        : {percentile(latencies, 95) * 1000:.2f} ms")
        print(f"P99 Latency        : {percentile(latencies, 99) * 1000:.2f} ms")
        print(f"Max Latency        : {max(latencies) * 1000:.2f} ms")

    print("=" * 50)


# --------------------------------------------------
# CLI
# --------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Intilaq AI Login Traffic Generator"
    )

    parser.add_argument(
        "mode",
        choices=["normal", "errors", "slow", "incident"],
    )

    parser.add_argument(
        "--base-url",
        default="https://omars-macbook-air.tail702803.ts.net:8443",
    )

    parser.add_argument(
        "--duration",
        type=float,
        default=60,
    )

    parser.add_argument(
        "--rate",
        type=float,
        default=2.0,
    )

    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
    )

    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable TLS certificate verification (local diagnostics only)",
    )

    args = parser.parse_args()

    if not TEST_USER_EMAIL or not TEST_USER_PASSWORD:
        parser.error(
            "TEST_USER_EMAIL and TEST_USER_PASSWORD "
            "must exist in project .env"
        )

    if args.rate <= 0:
        parser.error("--rate must be greater than 0")

    if args.duration <= 0:
        parser.error("--duration must be greater than 0")

    if args.timeout <= 0:
        parser.error("--timeout must be greater than 0")

    if args.insecure:
        print(
            "WARNING: TLS certificate verification is disabled. "
            "Use only for local diagnostics."
        )
        ssl_context = ssl._create_unverified_context()
    else:
        ssl_context = ssl.create_default_context()

    run(
        mode=args.mode,
        base_url=args.base_url,
        duration=args.duration,
        rate=args.rate,
        timeout=args.timeout,
        ssl_context=ssl_context,
    )


if __name__ == "__main__":
    main()
