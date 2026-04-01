"""
Kill switch - immediately shuts down a specific agent or the entire fleet.

Sends a kill intent that the target agent must honor. Logs the action
to the governance audit trail with reason and operator identity.

Usage:
    export AXME_API_KEY="your-key"

    # Kill a single agent
    python kill_switch.py --agent gov-data-analyst --reason "cost cap exceeded"

    # Kill the entire fleet
    python kill_switch.py --all --reason "security incident"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

from axme import AxmeClient, AxmeClientConfig


ALL_AGENTS = [
    "gov-data-analyst",
    "gov-report-generator",
    "gov-code-reviewer",
]


def kill_agent(client: AxmeClient, agent_address: str, reason: str, operator: str) -> str:
    """Send a kill switch intent to a single agent."""
    intent_id = client.send_intent({
        "intent_type": "intent.governance.kill_switch.v1",
        "to_agent": f"agent://myorg/production/{agent_address}",
        "payload": {
            "action": "kill",
            "reason": reason,
            "operator": operator,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "force": True,
        },
    })
    return intent_id


def log_kill_event(client: AxmeClient, agents: list[str], reason: str, operator: str) -> str:
    """Log the kill switch activation to the audit trail."""
    intent_id = client.send_intent({
        "intent_type": "intent.governance.audit_log.v1",
        "to_agent": "agent://myorg/governance/audit",
        "payload": {
            "event_type": "kill_switch_activated",
            "agents": agents,
            "reason": reason,
            "operator": operator,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
    })
    return intent_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent kill switch")
    parser.add_argument("--agent", help="Specific agent address to kill")
    parser.add_argument("--all", action="store_true", help="Kill all agents in the fleet")
    parser.add_argument("--reason", required=True, help="Reason for kill switch activation")
    parser.add_argument("--operator", default="admin", help="Operator identity (default: admin)")
    args = parser.parse_args()

    if not args.agent and not args.all:
        print("Error: specify --agent <address> or --all", file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get("AXME_API_KEY")
    if not api_key:
        print("Error: AXME_API_KEY environment variable is required", file=sys.stderr)
        sys.exit(1)

    client = AxmeClient(AxmeClientConfig(api_key=api_key))

    targets = ALL_AGENTS if args.all else [args.agent]

    print(f"KILL SWITCH ACTIVATED")
    print(f"  Reason:   {args.reason}")
    print(f"  Operator: {args.operator}")
    print(f"  Targets:  {len(targets)} agent(s)")
    print()

    kill_intents = []
    for agent_addr in targets:
        intent_id = kill_agent(client, agent_addr, args.reason, args.operator)
        kill_intents.append(intent_id)
        print(f"  KILLED: {agent_addr} (intent: {intent_id})")

    # Log to audit trail
    audit_id = log_kill_event(client, targets, args.reason, args.operator)
    print(f"\n  Audit log: {audit_id}")
    print(f"\n{len(targets)} agent(s) killed. Check dashboard for status.")


if __name__ == "__main__":
    main()
