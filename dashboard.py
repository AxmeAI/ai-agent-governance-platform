"""
Fleet dashboard - displays real-time status of all governed agents.

Polls agent heartbeats and displays a summary table with health,
cost, latency, and policy compliance status.

Usage:
    export AXME_API_KEY="your-key"
    python dashboard.py
"""

from __future__ import annotations

import os
import sys
import time

from axme import AxmeClient, AxmeClientConfig


MONITORED_AGENTS = [
    "gov-data-analyst",
    "gov-report-generator",
    "gov-code-reviewer",
]

COST_CAPS = {
    "gov-data-analyst": 50.0,
    "gov-report-generator": 30.0,
    "gov-code-reviewer": 100.0,
}


def health_status(last_seen: float | None, now: float) -> str:
    """Determine health status based on last heartbeat."""
    if last_seen is None:
        return "UNKNOWN"
    age = now - last_seen
    if age < 60:
        return "HEALTHY"
    if age < 180:
        return "DEGRADED"
    return "UNHEALTHY"


def cost_status(current: float, cap: float) -> str:
    """Determine cost compliance status."""
    ratio = current / cap if cap > 0 else 0
    if ratio >= 1.0:
        return "EXCEEDED"
    if ratio >= 0.8:
        return "WARNING"
    return "OK"


def print_dashboard(fleet_state: dict[str, dict]) -> None:
    """Print a formatted dashboard table."""
    now = time.time()

    print("\033[2J\033[H")  # Clear screen
    print("=" * 90)
    print("  AI AGENT GOVERNANCE DASHBOARD")
    print(f"  {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}")
    print("=" * 90)
    print()

    # Header
    print(f"  {'Agent':<25} {'Health':<12} {'Cost':<15} {'Latency':<12} {'Requests':<10} {'Policy':<10}")
    print(f"  {'-'*25} {'-'*12} {'-'*15} {'-'*12} {'-'*10} {'-'*10}")

    for agent_addr in MONITORED_AGENTS:
        state = fleet_state.get(agent_addr, {})
        metrics = state.get("metrics", {})
        last_seen = state.get("last_heartbeat")
        cap = COST_CAPS.get(agent_addr, 100.0)

        h_status = health_status(last_seen, now)
        current_cost = metrics.get("cost_usd", 0.0)
        c_status = cost_status(current_cost, cap)
        latency = metrics.get("avg_latency_ms", 0)
        reqs = metrics.get("requests_total", 0)

        cost_str = f"${current_cost:.2f}/${cap:.0f}"

        print(
            f"  {agent_addr:<25} "
            f"{h_status:<12} "
            f"{cost_str:<15} "
            f"{latency}ms{'':<6} "
            f"{reqs:<10} "
            f"{c_status:<10}"
        )

    print()
    print("-" * 90)

    # Summary
    total_cost = sum(
        fleet_state.get(a, {}).get("metrics", {}).get("cost_usd", 0.0)
        for a in MONITORED_AGENTS
    )
    total_cap = sum(COST_CAPS.values())
    healthy_count = sum(
        1 for a in MONITORED_AGENTS
        if health_status(fleet_state.get(a, {}).get("last_heartbeat"), now) == "HEALTHY"
    )

    print(f"  Fleet: {healthy_count}/{len(MONITORED_AGENTS)} healthy | "
          f"Total cost: ${total_cost:.2f}/${total_cap:.0f} | "
          f"Budget used: {total_cost/total_cap*100:.0f}%")
    print()

    # Violations
    violations = []
    for agent_addr in MONITORED_AGENTS:
        state = fleet_state.get(agent_addr, {})
        metrics = state.get("metrics", {})
        cap = COST_CAPS.get(agent_addr, 100.0)
        current_cost = metrics.get("cost_usd", 0.0)

        h = health_status(state.get("last_heartbeat"), now)
        if h == "UNHEALTHY":
            violations.append(f"  [HEALTH] {agent_addr}: no heartbeat for >3 min")
        if current_cost >= cap:
            violations.append(f"  [COST]   {agent_addr}: ${current_cost:.2f} exceeded cap ${cap:.0f}")
        elif current_cost >= cap * 0.8:
            violations.append(f"  [COST]   {agent_addr}: ${current_cost:.2f} approaching cap ${cap:.0f}")

    if violations:
        print("  ACTIVE VIOLATIONS:")
        for v in violations:
            print(f"    {v}")
    else:
        print("  No active violations.")

    print()
    print("=" * 90)
    print("  Refreshing in 10s... (Ctrl+C to stop)")


def main() -> None:
    api_key = os.environ.get("AXME_API_KEY")
    if not api_key:
        print("Error: AXME_API_KEY environment variable is required", file=sys.stderr)
        sys.exit(1)

    client = AxmeClient(AxmeClientConfig(api_key=api_key))

    # Simulated fleet state (in production, this reads from AXME intent history)
    fleet_state: dict[str, dict] = {}

    print("Starting governance dashboard...")
    print("Listening for agent heartbeats...\n")

    # In production: poll heartbeat intents via client.listen()
    # For demo: simulate incoming heartbeats
    import random

    while True:
        now = time.time()

        # Simulate heartbeat updates
        for agent_addr in MONITORED_AGENTS:
            if random.random() > 0.1:  # 90% chance agent is responsive
                metrics_base = {
                    "gov-data-analyst": {"cost": 2.50, "latency": 1200, "tasks": 15},
                    "gov-report-generator": {"cost": 1.80, "latency": 2400, "tasks": 8},
                    "gov-code-reviewer": {"cost": 4.20, "latency": 3100, "tasks": 5},
                }
                base = metrics_base.get(agent_addr, metrics_base["gov-data-analyst"])

                uptime_hours = (now % 86400) / 3600  # hours since midnight
                fleet_state[agent_addr] = {
                    "last_heartbeat": now,
                    "status": "healthy",
                    "metrics": {
                        "cost_usd": round(base["cost"] * uptime_hours * 0.3, 2),
                        "avg_latency_ms": base["latency"] + random.randint(-200, 200),
                        "requests_total": int(base["tasks"] * uptime_hours),
                        "tokens_used": int(base["tasks"] * uptime_hours * 4000),
                    },
                }

        print_dashboard(fleet_state)
        time.sleep(10)


if __name__ == "__main__":
    main()
