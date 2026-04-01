"""
Policy enforcer - monitors agent fleet and enforces governance policies.

Listens for heartbeats and task requests. Checks cost caps, tool permissions,
and approval thresholds. Triggers kill switch when policies are violated.

Usage:
    export AXME_API_KEY="<agent-key>"
    python policy_enforcer.py
"""

from __future__ import annotations

import json
import os
import sys
import time

sys.stdout.reconfigure(line_buffering=True)

from axme import AxmeClient, AxmeClientConfig


ENFORCER_ADDRESS = "gov-policy-enforcer"

# Policy definitions per agent
POLICIES = {
    "gov-data-analyst": {
        "cost_cap_usd": 50.0,
        "max_tokens_per_request": 8000,
        "allowed_tools": ["sql_query", "chart_generate", "export_csv"],
        "require_approval_above_usd": 25.0,
        "max_missed_heartbeats": 3,
    },
    "gov-report-generator": {
        "cost_cap_usd": 30.0,
        "max_tokens_per_request": 16000,
        "allowed_tools": ["read_file", "write_report", "send_email"],
        "require_approval_above_usd": 15.0,
        "max_missed_heartbeats": 3,
    },
    "gov-code-reviewer": {
        "cost_cap_usd": 100.0,
        "max_tokens_per_request": 32000,
        "allowed_tools": ["read_repo", "post_comment", "approve_pr"],
        "require_approval_above_usd": 50.0,
        "max_missed_heartbeats": 3,
    },
}

# Track agent state
agent_state: dict[str, dict] = {}


def check_cost_cap(agent_address: str, current_cost: float) -> dict | None:
    """Check if agent has exceeded its cost cap."""
    policy = POLICIES.get(agent_address, {})
    cap = policy.get("cost_cap_usd", 100.0)

    if current_cost >= cap:
        return {
            "violation": "cost_cap_exceeded",
            "agent": agent_address,
            "current_cost": current_cost,
            "cap": cap,
            "action": "kill_switch",
            "severity": "critical",
        }

    if current_cost >= cap * 0.8:
        return {
            "violation": "cost_cap_warning",
            "agent": agent_address,
            "current_cost": current_cost,
            "cap": cap,
            "action": "alert",
            "severity": "warning",
        }

    return None


def check_tool_permission(agent_address: str, tool_name: str) -> dict | None:
    """Check if agent is allowed to use a specific tool."""
    policy = POLICIES.get(agent_address, {})
    allowed = policy.get("allowed_tools", [])

    if tool_name not in allowed:
        return {
            "violation": "unauthorized_tool",
            "agent": agent_address,
            "tool": tool_name,
            "allowed_tools": allowed,
            "action": "block_and_alert",
            "severity": "critical",
        }

    return None


def check_approval_required(agent_address: str, estimated_cost: float) -> dict | None:
    """Check if a task requires human approval based on cost."""
    policy = POLICIES.get(agent_address, {})
    threshold = policy.get("require_approval_above_usd", 50.0)

    if estimated_cost > threshold:
        return {
            "violation": "approval_required",
            "agent": agent_address,
            "estimated_cost": estimated_cost,
            "threshold": threshold,
            "action": "pause_and_request_approval",
            "severity": "info",
        }

    return None


def trigger_kill_switch(client: AxmeClient, agent_address: str, reason: dict) -> str:
    """Send a kill switch intent to shut down an agent."""
    intent_id = client.send_intent({
        "intent_type": "intent.governance.kill_switch.v1",
        "to_agent": f"agent://myorg/production/{agent_address}",
        "payload": {
            "action": "kill",
            "reason": reason["violation"],
            "details": reason,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
    })
    return intent_id


def log_audit_event(client: AxmeClient, event: dict) -> str:
    """Log a governance event to the audit trail."""
    intent_id = client.send_intent({
        "intent_type": "intent.governance.audit_log.v1",
        "to_agent": "agent://myorg/governance/audit",
        "payload": {
            "event": event,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source": "policy-enforcer",
        },
    })
    return intent_id


def handle_heartbeat(client: AxmeClient, payload: dict) -> None:
    """Process a heartbeat and check policies."""
    agent_addr = payload.get("agent_address", "unknown")
    metrics = payload.get("metrics", {})
    cost = metrics.get("cost_usd", 0.0)

    # Update agent state
    agent_state[agent_addr] = {
        "last_heartbeat": time.time(),
        "status": payload.get("status", "unknown"),
        "cost_usd": cost,
        "metrics": metrics,
    }

    # Check cost cap
    violation = check_cost_cap(agent_addr, cost)
    if violation:
        print(f"\n  ** VIOLATION: {violation['violation']} for {agent_addr} **")
        print(f"     Cost: ${cost:.2f} / Cap: ${violation['cap']:.2f}")

        if violation["action"] == "kill_switch":
            kill_id = trigger_kill_switch(client, agent_addr, violation)
            print(f"     KILL SWITCH triggered: {kill_id}")
            log_audit_event(client, {
                "type": "kill_switch_triggered",
                "agent": agent_addr,
                "reason": violation,
                "kill_intent": kill_id,
            })
        else:
            print(f"     Warning alert sent")
            log_audit_event(client, {
                "type": "cost_warning",
                "agent": agent_addr,
                "details": violation,
            })


def handle_tool_request(client: AxmeClient, payload: dict) -> None:
    """Check if an agent is allowed to use a requested tool."""
    agent_addr = payload.get("agent_address", "unknown")
    tool = payload.get("tool_name", "unknown")
    estimated_cost = payload.get("estimated_cost_usd", 0.0)

    # Check tool permission
    violation = check_tool_permission(agent_addr, tool)
    if violation:
        print(f"\n  ** BLOCKED: {agent_addr} tried to use unauthorized tool '{tool}' **")
        log_audit_event(client, {
            "type": "tool_blocked",
            "agent": agent_addr,
            "tool": tool,
            "details": violation,
        })
        return

    # Check approval threshold
    approval = check_approval_required(agent_addr, estimated_cost)
    if approval:
        print(f"\n  ** APPROVAL REQUIRED: {agent_addr} task costs ${estimated_cost:.2f} **")
        log_audit_event(client, {
            "type": "approval_requested",
            "agent": agent_addr,
            "estimated_cost": estimated_cost,
            "details": approval,
        })
        return

    print(f"  Tool permitted: {agent_addr} -> {tool} (${estimated_cost:.2f})")


def main() -> None:
    api_key = os.environ.get("AXME_API_KEY")
    if not api_key:
        print("Error: AXME_API_KEY environment variable is required", file=sys.stderr)
        sys.exit(1)

    client = AxmeClient(AxmeClientConfig(api_key=api_key))

    print("Policy enforcer running...")
    print(f"Monitoring {len(POLICIES)} agents")
    print("Listening for heartbeats and tool requests (Ctrl+C to stop)\n")

    for delivery in client.listen(ENFORCER_ADDRESS):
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

            intent_type = intent.get("intent_type", "")

            if "heartbeat" in intent_type:
                handle_heartbeat(client, payload)
            elif "tool_request" in intent_type:
                handle_tool_request(client, payload)
            else:
                print(f"  [{status}] Unhandled intent type: {intent_type}")

            client.resume_intent(intent_id, {
                "action": "complete",
                "processed_by": "policy-enforcer",
            })

        except Exception as e:
            print(f"  Error processing intent {intent_id}: {e}")


if __name__ == "__main__":
    main()
