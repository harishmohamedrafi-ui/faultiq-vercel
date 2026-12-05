#!/usr/bin/env python3
"""Inject a reproducible fault scenario into a running FAULTIQ backend."""
import argparse
import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Inject FAULTIQ demo scenario")
    parser.add_argument(
        "scenario",
        choices=["bad_deployment", "memory_leak", "cbse_scan_corruption", "checkout_payment_config"],
        help="Scenario ID to inject",
    )
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Backend base URL")
    parser.add_argument("--regression", action="store_true", help="Simulate post-action regression to trigger auto-rollback")
    args = parser.parse_args()

    resp = httpx.post(
        f"{args.url}/api/demo/inject-fault",
        json={"scenario_id": args.scenario, "simulate_regression": args.regression},
        timeout=20.0,
    )
    resp.raise_for_status()
    print(resp.text)


if __name__ == "__main__":
    main()
