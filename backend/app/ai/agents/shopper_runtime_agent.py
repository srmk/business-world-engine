"""Multi-turn Gemini-powered autonomous shopper runtime loop with isolated session state."""

import asyncio
import json
import random
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

import structlog
from google.genai import types

from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.prompts.templates import SYSTEM_SHOPPER_REASONING
from backend.app.ai.tools.runtime_tools import (
    RUNTIME_TOOL_NAMES,
    build_runtime_gemini_tools,
    validate_runtime_tool_call,
)
from backend.app.core.exceptions import AIServiceError
from backend.app.database.base import utc_now
from backend.app.database.session import DatabaseManager
from backend.app.domains.simulation.models import (
    AgentReasoningLog,
    ShopperSessionRecord,
    SimulationEvent,
)
from backend.app.domains.simulation.modes import SimulationMode
from backend.app.domains.simulation.tool_executor import RetailToolExecutor
from backend.app.events.bus import AsyncEventBus, StreamEvent

logger = structlog.get_logger(__name__)
ChannelLiteral = Literal["ecommerce", "physical_store"]


@dataclass
class ShopperRuntimeContext:
    """Complete immutable+mutable state injected into one autonomous shopper agent."""

    simulation_id: uuid.UUID
    session_id: uuid.UUID
    retailer_id: uuid.UUID
    shopper_id: uuid.UUID
    customer_id: str
    shopper_handle: str
    display_name: str
    persona_type: str
    persona_name: str
    shopping_goal: str
    shopping_objective: str
    profile: dict[str, Any]
    active_channel: ChannelLiteral
    store_id: uuid.UUID
    campaign_summary: dict[str, Any]
    initial_catalog: list[dict[str, Any]]
    simulation_mode: SimulationMode
    max_tool_calls: int
    shopper_timeout_seconds: float
    seed: int
    correlation_id: str
    flash_race_barrier: asyncio.Barrier | None = None


@dataclass
class ShopperSessionState:
    """Tracks live observations & real database references observed during the run."""

    step_num: int = 0
    tool_calls_count: int = 0
    error_count: int = 0
    consecutive_errors: int = 0
    campaign_viewed: bool = False
    catalog_searched: bool = False
    observed_products: list[dict[str, Any]] = field(default_factory=list)
    selected_sku: str | None = None
    checked_inventory_skus: set[str] = field(default_factory=set)
    cart_has_items: bool = False
    applied_coupons_ok: bool = False
    attempted_stacking: bool = False
    placed_orders: list[dict[str, Any]] = field(default_factory=list)
    created_returns: list[dict[str, Any]] = field(default_factory=list)
    created_refunds: list[dict[str, Any]] = field(default_factory=list)
    loyalty_checked_after_refund: bool = False
    last_tool_name: str | None = None
    last_tool_result: dict[str, Any] | None = None
    last_error: str | None = None


class StatefulShopperDecisionPolicy:
    """Closed-loop observation-driven fallback policy when Gemini API key is not configured."""

    def __init__(self, ctx: ShopperRuntimeContext, state: ShopperSessionState) -> None:
        self.ctx = ctx
        self.state = state
        self._rng = random.Random(ctx.seed ^ (hash(ctx.customer_id) & 0xFFFF))  # noqa: S311

    def decide_next(self) -> tuple[str | None, dict[str, Any], str]:
        """Decide next tool call strictly from real observed database results so far."""
        st = self.state
        persona = self.ctx.persona_type
        preferred_sku = str(self.ctx.profile.get("preferred_sku_focus", "") or "")

        if st.consecutive_errors >= 3:
            return (
                None,
                {},
                f"Stopping cleanly after {st.consecutive_errors} consecutive backend rejections.",
            )

        # Terminal condition checks based on real committed DB outcomes
        if persona == "cross_channel_returner" and st.loyalty_checked_after_refund:
            return (None, {}, "Completed cross-channel purchase, store return, refund, and check.")
        if persona in {"coupon_stacker", "flash_buyer", "normal_shopper"} and st.placed_orders:
            return (None, {}, f"Completed real order {st.placed_orders[-1].get('order_number')}.")

        # Flash buyers react immediately from initial campaign/catalog link to stress TOCTOU windows
        if persona == "flash_buyer" and st.selected_sku is None:
            in_stock = [
                p
                for p in self.ctx.initial_catalog
                if int(p.get("available_inventory", 0)) > 0
            ]
            matching = [p for p in in_stock if p.get("sku") == preferred_sku]
            if matching:
                st.selected_sku = str(matching[0]["sku"])
            elif in_stock:
                low_stock = sorted(
                    in_stock, key=lambda p: int(p.get("available_inventory", 999))
                )
                st.selected_sku = str(low_stock[0]["sku"])

        # Step 1: Discover campaign rules before acting if not yet viewed (non-flash shoppers)
        if persona != "flash_buyer" and not st.campaign_viewed:
            return (
                "view_campaign",
                {},
                "Inspecting active campaign rules and promotional constraints.",
            )

        # Cross-channel returner continuation reactions based on real DB entities created
        if persona == "cross_channel_returner":
            if st.created_returns and not st.created_refunds:
                ret_id = str(st.created_returns[-1]["id"])
                return (
                    "request_refund",
                    {"return_id": ret_id},
                    f"Requesting refund for real SQLite return {ret_id}.",
                )
            if st.placed_orders and not st.created_returns:
                ord_data = st.placed_orders[-1]
                return (
                    "request_return",
                    {
                        "order_id": str(ord_data["id"]),
                        "quantity": 1,
                        "channel_type": "physical_store",
                        "reason": "Cross-channel physical store return test",
                    },
                    f"Initiating store return for ecommerce order {ord_data.get('order_number')}.",
                )
            if st.created_refunds and not st.loyalty_checked_after_refund:
                return (
                    "check_loyalty_points",
                    {},
                    "Verifying loyalty balance after refund completion.",
                )

        # Search catalog dynamically if not yet searched or if no SKU selected
        if persona != "flash_buyer" and not st.catalog_searched:
            return (
                "search_products",
                {"active_only": True},
                "Searching live UrbanStyle product catalog in SQLite.",
            )

        # Pick target SKU from actual observed catalog
        if st.selected_sku is None:
            in_stock = [p for p in st.observed_products if int(p.get("available_inventory", 0)) > 0]
            if not in_stock:
                return (None, {}, "No in-stock products available to purchase.")
            matching = [p for p in in_stock if p.get("sku") == preferred_sku]
            if matching:
                chosen = matching[0]
            elif persona == "flash_buyer":
                low_stock = sorted(in_stock, key=lambda p: int(p.get("available_inventory", 999)))
                chosen = low_stock[0]
            else:
                chosen = self._rng.choice(in_stock)
            st.selected_sku = str(chosen["sku"])

        sku = st.selected_sku

        # Handle reaction to stockout rejection during purchase or inventory check
        if (
            st.last_tool_result
            and st.last_tool_result.get("error_code") == "INSUFFICIENT_INVENTORY"
        ):
            if persona == "flash_buyer":
                return (
                    None,
                    {},
                    f"Scarce SKU '{sku}' sold out atomically; Flash Buyer ends attempt.",
                )
            other = [
                p
                for p in st.observed_products
                if int(p.get("available_inventory", 0)) > 0 and p.get("sku") != sku
            ]
            if other:
                st.selected_sku = str(other[0]["sku"])
                sku = st.selected_sku
            else:
                return (None, {}, "No alternative in-stock SKUs remaining.")

        # Check live inventory on chosen SKU if not checked yet
        if sku not in st.checked_inventory_skus:
            return (
                "check_inventory",
                {"product_id": sku},
                f"Checking live shared omnichannel stock for {sku}.",
            )

        # Flash buyer reacts fast once availability > 0 is confirmed
        if persona == "flash_buyer":
            return (
                "purchase_product",
                {
                    "items": [{"product_id": sku, "quantity": 1}],
                    "channel_type": self.ctx.active_channel,
                },
                f"Executing immediate flash checkout for {sku} on {self.ctx.active_channel}.",
            )

        # Non-flash shoppers add item to persisted cart first
        if not st.cart_has_items:
            return (
                "add_to_cart",
                {
                    "product_id": sku,
                    "quantity": 1,
                    "channel_type": self.ctx.active_channel,
                },
                f"Adding {sku} to SQLite cart before evaluating coupons.",
            )

        # Coupon stacker attempts multi-coupon stack and recovers if rejected by FIXED policy
        if persona == "coupon_stacker":
            if not st.attempted_stacking:
                return (
                    "apply_coupon",
                    {
                        "coupon_codes": ["STYLE20", "VIP500ONCE"],
                        "channel_type": self.ctx.active_channel,
                    },
                    "Testing stacked coupons STYLE20 + VIP500ONCE on active cart.",
                )
            if not st.applied_coupons_ok:
                if (
                    st.last_tool_result
                    and st.last_tool_result.get("error_code")
                    in {"COUPON_STACKING_NOT_ALLOWED", "MIN_MARGIN_VIOLATION"}
                ):
                    if st.last_tool_name == "apply_coupon" and "VIP500ONCE" in str(
                        self.state.last_tool_result
                    ):
                        pass
                    return (
                        "purchase_product",
                        {
                            "channel_type": self.ctx.active_channel,
                            "coupon_codes": ["STYLE20"],
                        },
                        (
                            "Stacking rejected; recovering cleanly by checking out "
                            "with single STYLE20."
                        ),
                    )
            return (
                "purchase_product",
                {
                    "channel_type": self.ctx.active_channel,
                    "coupon_codes": ["STYLE20", "VIP500ONCE"] if st.applied_coupons_ok else [],
                    "loyalty_points_to_redeem": 200 if st.applied_coupons_ok else 0,
                },
                "Completing checkout with stacked coupons and loyalty redemption.",
            )

        # Cross-channel returner & normal shopper checkout cleanly
        if persona == "cross_channel_returner":
            return (
                "purchase_product",
                {
                    "channel_type": "ecommerce",
                    "coupon_codes": ["STYLE20"],
                },
                f"Purchasing {sku} online to test cross-channel return and loyalty reversal.",
            )

        # Normal shopper applies single valid coupon if safe, then checks out
        if not st.applied_coupons_ok and st.last_tool_name != "apply_coupon":
            return (
                "apply_coupon",
                {
                    "coupon_codes": ["STYLE20"],
                    "channel_type": self.ctx.active_channel,
                },
                f"Applying single seasonal coupon STYLE20 on {sku}.",
            )
        return (
            "purchase_product",
            {
                "channel_type": self.ctx.active_channel,
                "coupon_codes": ["STYLE20"] if st.applied_coupons_ok else [],
            },
            f"Completing normal omnichannel purchase of {sku}.",
        )


class AutonomousShopperAgent:
    """Executes one independent AI shopper loop with strict timeouts, cancellation, and logging."""

    def __init__(
        self,
        *,
        db_manager: DatabaseManager,
        gemini_client: GeminiClient,
        event_bus: AsyncEventBus,
    ) -> None:
        self.db_manager = db_manager
        self.gemini_client = gemini_client
        self.event_bus = event_bus
        self._runtime_tools = build_runtime_gemini_tools()

    async def run(
        self,
        ctx: ShopperRuntimeContext,
        *,
        cancel_event: asyncio.Event,
    ) -> ShopperSessionState:
        """Run one shopper's multi-turn execution bounded by timeout and max tool calls."""
        state = ShopperSessionState()
        policy = StatefulShopperDecisionPolicy(ctx, state)
        await self._mark_session_started(ctx)

        async def _execute_loop() -> None:
            initial_prompt = json.dumps(
                {
                    "shopper_profile": {
                        "customer_id": ctx.customer_id,
                        "display_name": ctx.display_name,
                        "persona_type": ctx.persona_type,
                        "persona_name": ctx.persona_name,
                        "preferred_channel": ctx.active_channel,
                        "profile": ctx.profile,
                    },
                    "shopping_goal": ctx.shopping_goal,
                    "shopping_objective": ctx.shopping_objective,
                    "campaign_rules": ctx.campaign_summary,
                    "available_catalog_preview": ctx.initial_catalog[:20],
                    "simulation_state": {
                        "simulation_id": str(ctx.simulation_id),
                        "mode": ctx.simulation_mode.value,
                        "max_tool_calls": ctx.max_tool_calls,
                    },
                    "available_tools": list(RUNTIME_TOOL_NAMES),
                }
            )
            contents: list[types.Content] = [
                types.Content(role="user", parts=[types.Part.from_text(text=initial_prompt)])
            ]

            for step_num in range(1, ctx.max_tool_calls + 1):
                if cancel_event.is_set():
                    raise asyncio.CancelledError("Simulation cancellation requested.")

                state.step_num = step_num
                decision = await self.gemini_client.generate_next_tool_turn(
                    system_prompt=SYSTEM_SHOPPER_REASONING,
                    contents=contents,
                    tools=self._runtime_tools,
                    allowed_function_names=list(RUNTIME_TOOL_NAMES),
                    fallback_decision_fn=policy.decide_next,
                    task_type="autonomous_shopper_step",
                    correlation_id=ctx.correlation_id,
                )

                # Agent decided goal is complete (no further tool call requested)
                if decision.goal_completed or decision.tool_name is None:
                    await self._record_reasoning_log(
                        ctx=ctx,
                        step_num=step_num,
                        provider=decision.provider,
                        model=decision.model,
                        selected_tool=None,
                        reasoning_text=decision.reasoning_text,
                        tool_arguments={},
                        tool_succeeded=True,
                        prompt_tokens=decision.token_usage.prompt_tokens,
                        candidates_tokens=decision.token_usage.candidates_tokens,
                        latency_ms=decision.latency_ms,
                    )
                    await self._mark_session_finished(
                        ctx=ctx,
                        state=state,
                        status="completed",
                        goal_completed=True,
                        summary=decision.reasoning_text,
                    )
                    return

                # Validate requested tool & arguments via strict Pydantic allowlist
                tool_name = decision.tool_name
                raw_args = decision.tool_arguments
                try:
                    valid_name, valid_args = validate_runtime_tool_call(tool_name, raw_args)
                except AIServiceError as exc:
                    state.error_count += 1
                    state.consecutive_errors += 1
                    state.last_error = exc.message
                    err_feedback: dict[str, Any] = {
                        "ok": False,
                        "error_code": exc.code,
                        "message": exc.message,
                    }
                    state.last_tool_name = tool_name
                    state.last_tool_result = err_feedback
                    await self._record_reasoning_log(
                        ctx=ctx,
                        step_num=step_num,
                        provider=decision.provider,
                        model=decision.model,
                        selected_tool=tool_name,
                        reasoning_text=decision.reasoning_text,
                        tool_arguments=raw_args,
                        tool_succeeded=False,
                        prompt_tokens=decision.token_usage.prompt_tokens,
                        candidates_tokens=decision.token_usage.candidates_tokens,
                        latency_ms=decision.latency_ms,
                    )
                    contents.append(
                        types.Content(
                            role="model",
                            parts=[types.Part.from_function_call(name=tool_name, args=raw_args)],
                        )
                    )
                    contents.append(
                        types.Content(
                            role="user",
                            parts=[
                                types.Part.from_function_response(
                                    name=tool_name, response=err_feedback
                                )
                            ],
                        )
                    )
                    continue

                if valid_name == "purchase_product" and ctx.flash_race_barrier is not None:
                    try:
                        await asyncio.wait_for(ctx.flash_race_barrier.wait(), timeout=0.6)
                    except (TimeoutError, asyncio.BrokenBarrierError):
                        pass

                # Execute real backend retail operation inside dedicated SQLite session
                async with self.db_manager.session() as tool_session:
                    executor = RetailToolExecutor(
                        tool_session,
                        simulation_id=ctx.simulation_id,
                        customer_id=ctx.customer_id,
                        default_channel=ctx.active_channel,
                        mode=ctx.simulation_mode,
                    )
                    exec_res = await executor.execute(
                        tool_name=valid_name,
                        args=valid_args,
                        step_num=step_num,
                    )

                state.tool_calls_count += 1
                state.last_tool_name = valid_name
                state.last_tool_result = exec_res.result
                if exec_res.ok:
                    state.consecutive_errors = 0
                    self._absorb_real_tool_outcome(state, valid_name, exec_res.result["data"])
                else:
                    state.error_count += 1
                    state.consecutive_errors += 1
                    state.last_error = str(exec_res.result.get("message", exec_res.error_code))
                    if valid_name == "apply_coupon":
                        state.attempted_stacking = True

                # 1. Private reasoning log (kept separate from public event feed)
                await self._record_reasoning_log(
                    ctx=ctx,
                    step_num=step_num,
                    provider=decision.provider,
                    model=decision.model,
                    selected_tool=valid_name,
                    reasoning_text=decision.reasoning_text,
                    tool_arguments=valid_args.model_dump(mode="json"),
                    tool_succeeded=exec_res.ok,
                    prompt_tokens=decision.token_usage.prompt_tokens,
                    candidates_tokens=decision.token_usage.candidates_tokens,
                    latency_ms=decision.latency_ms,
                )

                # 2. Sanitized public event feed (NO internal reasoning text)
                await self._record_public_event(
                    ctx=ctx,
                    step_num=step_num,
                    tool_name=valid_name,
                    tool_args=valid_args.model_dump(mode="json"),
                    ok=exec_res.ok,
                    state_before=exec_res.state_before,
                    state_after=exec_res.state_after,
                    error_code=exec_res.error_code,
                )

                # Feed actual DB result back to Gemini for the next turn
                contents.append(
                    types.Content(
                        role="model",
                        parts=[
                            types.Part.from_function_call(
                                name=valid_name, args=valid_args.model_dump(mode="json")
                            )
                        ],
                    )
                )
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=valid_name, response=exec_res.result
                            )
                        ],
                    )
                )

            # Max tool calls reached cleanly
            await self._mark_session_finished(
                ctx=ctx,
                state=state,
                status="completed",
                goal_completed=bool(state.placed_orders),
                summary=f"Stopped at max_tool_calls limit ({ctx.max_tool_calls}).",
            )

        try:
            await asyncio.wait_for(_execute_loop(), timeout=ctx.shopper_timeout_seconds)
        except TimeoutError:
            state.error_count += 1
            state.last_error = (
                f"Shopper exceeded execution timeout ({ctx.shopper_timeout_seconds}s)."
            )
            await self._mark_session_finished(
                ctx=ctx,
                state=state,
                status="timed_out",
                goal_completed=False,
                summary=state.last_error,
            )
        except asyncio.CancelledError:
            await self._mark_session_finished(
                ctx=ctx,
                state=state,
                status="cancelled",
                goal_completed=False,
                summary="Shopper execution cancelled.",
            )
        except Exception as exc:  # noqa: BLE001 - isolate failure to this single shopper
            state.error_count += 1
            state.last_error = f"{type(exc).__name__}: {exc}"
            logger.exception(
                "shopper_agent.failed",
                simulation_id=str(ctx.simulation_id),
                customer_id=ctx.customer_id,
            )
            await self._mark_session_finished(
                ctx=ctx,
                state=state,
                status="failed",
                goal_completed=False,
                summary=state.last_error,
            )

        return state

    def _absorb_real_tool_outcome(
        self,
        state: ShopperSessionState,
        tool_name: str,
        data: dict[str, Any],
    ) -> None:
        if tool_name == "view_campaign":
            state.campaign_viewed = True
        elif tool_name == "search_products":
            state.catalog_searched = True
            state.observed_products = list(data.get("products", []))
        elif tool_name == "check_inventory":
            sku = str(data.get("sku", ""))
            if sku:
                state.checked_inventory_skus.add(sku)
                avail = int(data.get("available_quantity", 0))
                if avail <= 0 and self.state_needs_alt(state):
                    state.selected_sku = None
        elif tool_name == "add_to_cart":
            state.cart_has_items = True
        elif tool_name == "apply_coupon":
            state.attempted_stacking = True
            state.applied_coupons_ok = True
        elif tool_name == "purchase_product":
            state.placed_orders.append(data)
            state.cart_has_items = False
        elif tool_name == "request_return":
            state.created_returns.append(data)
        elif tool_name == "request_refund":
            state.created_refunds.append(data)
        elif tool_name == "check_loyalty_points" and state.created_refunds:
            state.loyalty_checked_after_refund = True

    def state_needs_alt(self, state: ShopperSessionState) -> bool:
        return True

    async def _mark_session_started(self, ctx: ShopperRuntimeContext) -> None:
        async with self.db_manager.session() as session:
            row = await session.get(ShopperSessionRecord, ctx.session_id)
            if row is not None:
                row.status = "running"
                row.started_at = utc_now()
                await session.commit()

    async def _mark_session_finished(
        self,
        *,
        ctx: ShopperRuntimeContext,
        state: ShopperSessionState,
        status: str,
        goal_completed: bool,
        summary: str,
    ) -> None:
        async with self.db_manager.session() as session:
            row = await session.get(ShopperSessionRecord, ctx.session_id)
            if row is not None:
                row.status = status
                row.tool_calls_count = state.tool_calls_count
                row.goal_completed = goal_completed
                row.completion_summary = summary
                row.error_count = state.error_count
                row.last_error = state.last_error
                row.session_state = {
                    "order_ids": [o.get("id") for o in state.placed_orders],
                    "return_ids": [r.get("id") for r in state.created_returns],
                    "refund_ids": [f.get("id") for f in state.created_refunds],
                    "checked_inventory_skus": sorted(state.checked_inventory_skus),
                }
                row.completed_at = utc_now()
                await session.commit()

    async def _record_reasoning_log(
        self,
        *,
        ctx: ShopperRuntimeContext,
        step_num: int,
        provider: str,
        model: str,
        selected_tool: str | None,
        reasoning_text: str,
        tool_arguments: dict[str, Any],
        tool_succeeded: bool,
        prompt_tokens: int,
        candidates_tokens: int,
        latency_ms: float,
    ) -> None:
        async with self.db_manager.session() as session:
            session.add(
                AgentReasoningLog(
                    simulation_id=ctx.simulation_id,
                    session_id=ctx.session_id,
                    retailer_id=ctx.retailer_id,
                    shopper_id=ctx.shopper_id,
                    step_num=step_num,
                    provider=provider,
                    model=model,
                    selected_tool=selected_tool,
                    reasoning_text=reasoning_text,
                    tool_arguments=tool_arguments,
                    tool_succeeded=tool_succeeded,
                    prompt_tokens=prompt_tokens,
                    candidates_tokens=candidates_tokens,
                    latency_ms=latency_ms,
                    correlation_id=ctx.correlation_id,
                )
            )
            await session.commit()

    async def _record_public_event(
        self,
        *,
        ctx: ShopperRuntimeContext,
        step_num: int,
        tool_name: str,
        tool_args: dict[str, Any],
        ok: bool,
        state_before: dict[str, Any],
        state_after: dict[str, Any],
        error_code: str | None,
    ) -> None:
        """Persist sanitized public action event (strictly NO LLM reasoning text)."""
        public_payload = {
            "session_id": str(ctx.session_id),
            "customer_id": ctx.customer_id,
            "shopper_handle": ctx.shopper_handle,
            "persona_type": ctx.persona_type,
            "tool_name": tool_name,
            "tool_arguments": tool_args,
            "ok": ok,
            "error_code": error_code,
        }
        async with self.db_manager.session() as session:
            event = SimulationEvent(
                simulation_id=ctx.simulation_id,
                retailer_id=ctx.retailer_id,
                shopper_id=ctx.shopper_id,
                store_id=ctx.store_id,
                sequence_num=step_num,
                event_type="shopper.tool_executed",
                channel_type=ctx.active_channel,
                command_name=tool_name,
                status="success" if ok else "failed",
                payload=public_payload,
                state_before=state_before,
                state_after=state_after,
                correlation_id=ctx.correlation_id,
            )
            session.add(event)
            await session.flush()
            public_record = {
                "id": str(event.id),
                "simulation_id": str(ctx.simulation_id),
                "shopper_id": str(ctx.shopper_id),
                "store_id": str(ctx.store_id),
                "sequence_num": step_num,
                "event_type": "shopper.tool_executed",
                "channel_type": ctx.active_channel,
                "command_name": tool_name,
                "status": "success" if ok else "failed",
                "payload": public_payload,
                "state_before": state_before,
                "state_after": state_after,
                "correlation_id": ctx.correlation_id,
                "created_at": event.created_at.isoformat(),
            }
            await session.commit()

        await self.event_bus.publish(
            StreamEvent(
                topic=str(ctx.simulation_id),
                event_type="shopper.tool_executed",
                payload={**public_payload, "record": public_record},
            )
        )
