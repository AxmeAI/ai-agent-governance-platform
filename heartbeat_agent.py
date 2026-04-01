"""
Heartbeat agent - sends periodic health reports to the governance platform.

Each agent in the fleet reports its status, resource usage, and cost metrics.
If an agent misses heartbeats, the platform flags it as unhealthy.

Usage:
    export AXME_API_KEY="<agent-key>"
    python heartbeat_agent.py --agent gov-data-analyst
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time

sys.stdout.reconfigure(line_buffering=True)

from axme import AxmeClient, AxmeClientConfig


AGENT_METRICS = {
    "gov-data-analyst": {
        "model": "gpt-4o",
        "base_cost_per_hour": 2.50,
        "avg_latency_ms": 1200,
        "tasks_per_hour": 15,
    },
    "gov-report-generator": {
        "model": "claude-sonnet-4-20250514",
        "base_cost_per_hour": 1.80,
        "avg_latency_ms": 2400,
        "tasks_per_hour": 8,
    },
    "gov-code-reviewer": {
        "model": "gpt-4o",
        "base_cost_per_hour": 4.20,
        "avg_latency_ms": 3100,
        "tasks_per_hour": 5,
    },
}


def generate_heartbeat(agent_address: str, uptime_seconds: int) -> dict:
    """Generate a heartbeat payload with realistic metrics."""
    metrics = AGENT_METRICS.get(agent_address, AGENT_METRICS["gov-data-analyst"])
    hours_up = uptime_seconds / 3600

    return {
        "agent_address": agent_address,
        "status": "healthy",
        "uptime_seconds": uptime_seconds,
        "metrics": {
            "model": metrics["model"],
            "requests_total": int(metrics["tasks_per_hour"] * hours_up),
            "requests_failed": int(metrics["tasks_per_hour"] * hours_up * 0.02),
            "avg_latency_ms": metrics["avg_latency_ms"] + random.randint(-200, 200),
            "p99_latency_ms": metrics["avg_latency_ms"] * 3 + random.randint(-100, 300),
            "tokens_used": int(metrics["tasks_per_hour"] * hours_up * 4000),
            "cost_usd": round(metrics["base_cost_per_hour"] * hours_up, 2),
            "memory_mb": 256 + random.randint(-20, 80),
            "cpu_percent": round(random.uniform(5.0, 35.0), 1),
        },
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent heartbeat reporter")
    parser.add_argument(
        "--agent",
        default="gov-data-analyst",
        choices=list(AGENT_METRICS.keys()),
        help="Agent address to report heartbeats for",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Heartbeat interval in seconds (default: 30)",
    )
    args = parser.parse_args()

    api_key = os.environ.get("AXME_API_KEY")
    if not api_key:
        print("Error: AXME_API_KEY environment variable is required", file=sys.stderr)
        sys.exit(1)

    client = AxmeClient(AxmeClientConfig(api_key=api_key))
    start_time = time.time()

    print(f"Heartbeat reporter for {args.agent}")
    print(f"Interval: {args.interval}s")
    print("Sending heartbeats (Ctrl+C to stop)\n")

    beat_count = 0
    while True:
        uptime = int(time.time() - start_time)
        heartbeat = generate_heartbeat(args.agent, uptime)

        intent_id = client.send_intent({
            "intent_type": "intent.governance.heartbeat.v1",
            "to_agent": f"agent://myorg/governance/monitor",
            "payload": heartbeat,
        })

        beat_count += 1
        cost = heartbeat["metrics"]["cost_usd"]
        latency = heartbeat["metrics"]["avg_latency_ms"]
        reqs = heartbeat["metrics"]["requests_total"]
        print(
            f"  [{beat_count}] {args.agent} | "
            f"cost=${cost:.2f} | latency={latency}ms | "
            f"requests={reqs} | intent={intent_id[:12]}..."
        )

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
