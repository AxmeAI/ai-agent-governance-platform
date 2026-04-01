"""
Audit trail viewer - displays the governance audit log.

Shows all governance events: registrations, policy violations,
kill switch activations, tool blocks, and approval requests.

Usage:
    export AXME_API_KEY="your-key"
    python audit_trail.py
"""

from __future__ import annotations

import json
import os
import sys

from axme import AxmeClient, AxmeClientConfig


AUDIT_ADDRESS = "gov-audit-viewer"


def format_event(event: dict) -> str:
    """Format an audit event for display."""
    event_type = event.get("event_type", event.get("type", "unknown"))
    timestamp = event.get("timestamp", "unknown")
    agent = event.get("agent", event.get("agents", "unknown"))
    source = event.get("source", "unknown")

    lines = [f"  [{timestamp}] {event_type}"]
    lines.append(f"    Agent:  {agent}")
    lines.append(f"    Source: {source}")

    if event_type == "kill_switch_activated":
        lines.append(f"    Reason:   {event.get('reason', 'unknown')}")
        lines.append(f"    Operator: {event.get('operator', 'unknown')}")
    elif event_type == "kill_switch_triggered":
        reason = event.get("reason", {})
        lines.append(f"    Violation: {reason.get('violation', 'unknown')}")
        lines.append(f"    Cost:      ${reason.get('current_cost', 0):.2f} / ${reason.get('cap', 0):.2f}")
    elif event_type == "tool_blocked":
        lines.append(f"    Tool:    {event.get('tool', 'unknown')}")
        details = event.get("details", {})
        lines.append(f"    Allowed: {details.get('allowed_tools', [])}")
    elif event_type == "cost_warning":
        details = event.get("details", {})
        lines.append(f"    Cost:    ${details.get('current_cost', 0):.2f} / ${details.get('cap', 0):.2f}")
    elif event_type == "approval_requested":
        lines.append(f"    Est. cost: ${event.get('estimated_cost', 0):.2f}")

    return "\n".join(lines)


def main() -> None:
    api_key = os.environ.get("AXME_API_KEY")
    if not api_key:
        print("Error: AXME_API_KEY environment variable is required", file=sys.stderr)
        sys.exit(1)

    client = AxmeClient(AxmeClientConfig(api_key=api_key))

    print("Governance Audit Trail")
    print("=" * 70)
    print("Listening for audit events (Ctrl+C to stop)\n")

    event_count = 0
    for delivery in client.listen(AUDIT_ADDRESS):
        intent_id = delivery.get("intent_id", "")
        status = delivery.get("status", "")

        if not intent_id:
            continue

        if status not in ("DELIVERED", "CREATED", "IN_PROGRESS"):
            continue

        try:
            intent_data = client.get_intent(intent_id)
            intent = intent_data.get("intent", intent_data)
            payload = intent.get("payload", {})
            if "parent_payload" in payload:
                payload = payload["parent_payload"]

            event = payload.get("event", payload)
            event_count += 1

            print(f"\n--- Event #{event_count} ---")
            print(format_event(event))

            client.resume_intent(intent_id, {
                "action": "complete",
                "logged_by": "audit-viewer",
            })

        except Exception as e:
            print(f"  Error reading audit event: {e}")

    print(f"\nTotal events logged: {event_count}")


if __name__ == "__main__":
    main()
