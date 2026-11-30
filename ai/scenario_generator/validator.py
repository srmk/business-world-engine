"""Six-gate deterministic validation pipeline for executable retail test scenarios."""

from typing import Any, get_args

from pydantic import ValidationError

from ai.schemas.scenario import (
    CATEGORY_RECOMMENDED_INVARIANTS,
    CATEGORY_REQUIRED_DOMAINS,
    MAX_ACTORS_LIMIT,
    MAX_DURATION_SECONDS_LIMIT,
    MAX_TOTAL_STEPS_LIMIT,
    AllowlistedCommand,
    InvariantId,
    ScenarioPayload,
    ScenarioValidationReport,
    ValidationGateResult,
)

ALLOWLISTED_COMMAND_SET = frozenset(get_args(AllowlistedCommand))
VALID_INVARIANT_SET = frozenset(get_args(InvariantId))


def validate_scenario_pipeline(
    raw_payload: dict[str, Any] | ScenarioPayload,
    *,
    config_version_id: str | None = None,
    config_status: str | None = None,
    config_policy: dict[str, Any] | None = None,
    snapshot_id: str | None = None,
    snapshot_domain_counts: dict[str, int] | None = None,
    require_snapshot_data: bool = False,
) -> tuple[ScenarioPayload | None, ScenarioValidationReport]:
    """Run all 6 mandatory scenario validation gates deterministically."""
    gates: list[ValidationGateResult] = []
    parsed: ScenarioPayload | None = None

    # Gate 1: Schema validation
    if isinstance(raw_payload, ScenarioPayload):
        parsed = raw_payload
        gates.append(
            ValidationGateResult(
                gate="schema_validation",
                passed=True,
                messages=["Scenario conforms to strict ScenarioPayload schema."],
            )
        )
    else:
        try:
            parsed = ScenarioPayload.model_validate(raw_payload)
            gates.append(
                ValidationGateResult(
                    gate="schema_validation",
                    passed=True,
                    messages=["Scenario conforms to strict ScenarioPayload schema."],
                )
            )
        except ValidationError as exc:
            msgs = [f"{err.get('loc', ())}: {err.get('msg', 'Invalid')}" for err in exc.errors()]
            gates.append(
                ValidationGateResult(gate="schema_validation", passed=False, messages=msgs)
            )
            return None, ScenarioValidationReport(
                passed=False,
                gates=gates,
                checked_config_version_id=config_version_id,
                checked_snapshot_id=snapshot_id,
            )

    # Gate 2: Business-policy validation
    policy_msgs: list[str] = []
    policy_ok = True
    if config_version_id is not None:
        if config_status not in {"published", "superseded"}:
            policy_ok = False
            policy_msgs.append(
                f"Referenced business configuration version status is '{config_status}'; "
                "must be an immutable published version."
            )
        elif config_policy is not None:
            loyalty_rules = config_policy.get("loyalty_rules", {})
            uses_loyalty = any(
                step.command in {"earn_points", "redeem_points", "reverse_points"}
                for actor in parsed.actor_journeys
                for step in actor.steps
            )
            if uses_loyalty and not loyalty_rules.get("loyalty_enabled", False):
                policy_ok = False
                policy_msgs.append(
                    "Scenario invokes loyalty commands while loyalty_rules.loyalty_enabled "
                    "is false."
                )
            channel_overrides = {
                str(ov.get("channel_code", "")).upper()
                for ov in config_policy.get("overrides", {}).get("channel_overrides", [])
                if isinstance(ov, dict)
            }
            if policy_ok:
                policy_msgs.append(
                    f"Validated against immutable policy configuration ({len(channel_overrides)} "
                    "channel override(s))."
                )
    else:
        policy_msgs.append(
            "No specific configuration version pinned yet; structural policy check passed."
        )

    gates.append(
        ValidationGateResult(
            gate="business_policy_validation",
            passed=policy_ok,
            messages=policy_msgs,
        )
    )

    # Gate 3: Allowed-action validation
    action_msgs: list[str] = []
    action_ok = True
    for actor in parsed.actor_journeys:
        for step in actor.steps:
            if step.command not in ALLOWLISTED_COMMAND_SET:
                action_ok = False
                action_msgs.append(
                    f"Disallowed command '{step.command}' in actor '{actor.actor_key}'."
                )
    if action_ok:
        action_msgs.append("All actor commands belong to the allowlisted Digital Twin registry.")
    gates.append(
        ValidationGateResult(
            gate="allowed_action_validation",
            passed=action_ok,
            messages=action_msgs,
        )
    )

    # Gate 4: Resource & execution-limit validation
    limit_msgs: list[str] = []
    limit_ok = True
    actor_count = len(parsed.actor_journeys)
    total_steps = sum(len(actor.steps) for actor in parsed.actor_journeys)
    if actor_count > parsed.limits.max_actors or parsed.limits.max_actors > MAX_ACTORS_LIMIT:
        limit_ok = False
        limit_msgs.append(
            f"Actor count ({actor_count}) exceeds configured or platform max ({MAX_ACTORS_LIMIT})."
        )
    if (
        total_steps > parsed.limits.max_total_steps
        or parsed.limits.max_total_steps > MAX_TOTAL_STEPS_LIMIT
    ):
        limit_ok = False
        limit_msgs.append(
            f"Total steps ({total_steps}) exceeds configured or platform max "
            f"({MAX_TOTAL_STEPS_LIMIT})."
        )
    if parsed.limits.max_duration_seconds > MAX_DURATION_SECONDS_LIMIT:
        limit_ok = False
        limit_msgs.append(
            f"Duration limit exceeds platform cap ({MAX_DURATION_SECONDS_LIMIT}s)."
        )
    if limit_ok:
        limit_msgs.append(
            f"Within limits: {actor_count} actor(s), {total_steps} step(s), "
            f"{parsed.limits.max_duration_seconds}s cap."
        )
    gates.append(
        ValidationGateResult(
            gate="resource_limit_validation",
            passed=limit_ok,
            messages=limit_msgs,
        )
    )

    # Gate 5: Required-data validation
    data_msgs: list[str] = []
    data_ok = True
    needed_domains = sorted(
        set(parsed.required_data_domains) | set(CATEGORY_REQUIRED_DOMAINS[parsed.category])
    )
    if snapshot_domain_counts is not None:
        missing_domains = [
            dom for dom in needed_domains if snapshot_domain_counts.get(dom, 0) <= 0
        ]
        if missing_domains:
            data_ok = False
            data_msgs.append(
                f"Snapshot is missing required canonical data domains: "
                f"{', '.join(missing_domains)}."
            )
        else:
            data_msgs.append(
                f"Snapshot covers all required canonical domains: {', '.join(needed_domains)}."
            )
    elif require_snapshot_data:
        data_ok = False
        data_msgs.append("A Digital Twin snapshot is required to verify canonical data coverage.")
    else:
        data_msgs.append(
            f"Declared required domains ({', '.join(needed_domains)}); "
            "bind a Digital Twin snapshot before simulation execution."
        )
    gates.append(
        ValidationGateResult(
            gate="required_data_validation",
            passed=data_ok,
            messages=data_msgs,
        )
    )

    # Gate 6: Scenario-to-invariant coverage validation
    inv_msgs: list[str] = []
    inv_ok = True
    unknown_invs = [inv for inv in parsed.target_invariants if inv not in VALID_INVARIANT_SET]
    if unknown_invs:
        inv_ok = False
        inv_msgs.append(f"Unknown invariant IDs: {', '.join(unknown_invs)}.")
    recommended = set(CATEGORY_RECOMMENDED_INVARIANTS[parsed.category])
    if not (set(parsed.target_invariants) & recommended):
        inv_ok = False
        inv_msgs.append(
            f"Scenario targets {parsed.target_invariants}, which omits any invariant for "
            f"category '{parsed.category}' ({', '.join(sorted(recommended))})."
        )
    if inv_ok:
        inv_msgs.append(
            f"Covers {len(parsed.target_invariants)} deterministic invariant(s): "
            f"{', '.join(parsed.target_invariants)}."
        )
    gates.append(
        ValidationGateResult(
            gate="invariant_coverage_validation",
            passed=inv_ok,
            messages=inv_msgs,
        )
    )

    all_passed = all(g.passed for g in gates)
    return parsed, ScenarioValidationReport(
        passed=all_passed,
        gates=gates,
        checked_config_version_id=config_version_id,
        checked_snapshot_id=snapshot_id,
    )
