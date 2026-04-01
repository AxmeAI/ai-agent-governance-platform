"""
Register agents with the governance platform.

Registers a fleet of agents with metadata, policies, and health monitoring.
Each agent gets a unique address, cost cap, and heartbeat requirement.

Usage:
    export AXME_API_KEY="your-key"
    python register_agents.py
"""

from __future__ import annotations

import json
import os
import sys

from axme import AxmeClient, AxmeClientConfig


FLEET = [
    {
        "address": "gov-data-analyst",
        "display_name": "Data Analyst Agent",
        "metadata": {
            "team": "analytics",
            "framework": "langchain",
            "model": "gpt-4o",
            "environment": "production",
        },
        "policies": {
            "cost_cap_usd": 50.0,
            "max_tokens_per_request": 8000,
            "allowed_tools": ["sql_query", "chart_generate", "export_csv"],
            "require_approval_above_usd": 25.0,
        },
    },
    {
        "address": "gov-report-generator",
        "display_name": "Report Generator Agent",
        "metadata": {
            "team": "operations",
            "framework": "crewai",
            "model": "claude-sonnet-4-20250514",
            "environment": "production",
        },
        "policies": {
            "cost_cap_usd": 30.0,
            "max_tokens_per_request": 16000,
            "allowed_tools": ["read_file", "write_report", "send_email"],
            "require_approval_above_usd": 15.0,
        },
    },
    {
        "address": "gov-code-reviewer",
        "display_name": "Code Reviewer Agent",
        "metadata": {
            "team": "engineering",
            "framework": "autogen",
            "model": "gpt-4o",
            "environment": "production",
        },
        "policies": {
            "cost_cap_usd": 100.0,
            "max_tokens_per_request": 32000,
            "allowed_tools": ["read_repo", "post_comment", "approve_pr"],
            "require_approval_above_usd": 50.0,
        },
    },
]


def main() -> None:
    api_key = os.environ.get("AXME_API_KEY")
    if not api_key:
        print("Error: AXME_API_KEY environment variable is required", file=sys.stderr)
        sys.exit(1)

    client = AxmeClient(AxmeClientConfig(api_key=api_key))

    print("Registering agent fleet...\n")

    for agent_def in FLEET:
        intent_id = client.send_intent({
            "intent_type": "intent.governance.register_agent.v1",
            "to_agent": f"agent://myorg/production/{agent_def['address']}",
            "payload": {
                "action": "register",
                "agent_address": agent_def["address"],
                "display_name": agent_def["display_name"],
                "metadata": agent_def["metadata"],
                "policies": agent_def["policies"],
            },
        })
        print(f"  Registered: {agent_def['display_name']}")
        print(f"    Address:  {agent_def['address']}")
        print(f"    Cost cap: ${agent_def['policies']['cost_cap_usd']}")
        print(f"    Tools:    {agent_def['policies']['allowed_tools']}")
        print(f"    Intent:   {intent_id}\n")

    print(f"Fleet registered: {len(FLEET)} agents")
    print("\nRun 'python heartbeat_agent.py' to start health monitoring.")
    print("Run 'python dashboard.py' to view fleet status.")


if __name__ == "__main__":
    main()
