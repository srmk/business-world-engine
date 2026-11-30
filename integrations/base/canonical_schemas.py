"""Canonical retail domain field specs, decimal/timestamp parsing, and validation."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from integrations.base.contracts import CanonicalDomain, NormalizedResult, ValidationIssue

CANONICAL_SCHEMA_VERSION = "1.0.0"


@dataclass(frozen=True)
class CanonicalFieldSpec:
    """Definition of a canonical target field."""

    name: str
    field_type: str  # string | decimal | int | bool | datetime | json
    required: bool
    description: str


CANONICAL_DOMAIN_SPECS: dict[CanonicalDomain, list[CanonicalFieldSpec]] = {
    "products": [
        CanonicalFieldSpec("source_product_id", "string", True, "Source system product ID"),
        CanonicalFieldSpec("sku_code", "string", True, "Primary product code or SKU prefix"),
        CanonicalFieldSpec("name", "string", True, "Product display name"),
        CanonicalFieldSpec("brand", "string", False, "Brand name"),
        CanonicalFieldSpec("category", "string", False, "Product category"),
        CanonicalFieldSpec("status", "string", False, "Lifecycle status (active/inactive)"),
        CanonicalFieldSpec("source_updated_at", "datetime", False, "Source last-updated UTC time"),
    ],
    "product_variants": [
        CanonicalFieldSpec("source_variant_id", "string", True, "Source variant ID"),
        CanonicalFieldSpec("source_product_id", "string", True, "Parent source product ID"),
        CanonicalFieldSpec("sku", "string", True, "Unique sellable SKU"),
        CanonicalFieldSpec("title", "string", True, "Variant title"),
        CanonicalFieldSpec("attributes", "json", False, "Variant attributes JSON/object"),
        CanonicalFieldSpec("source_updated_at", "datetime", False, "Source last-updated UTC time"),
    ],
    "inventory": [
        CanonicalFieldSpec("source_record_id", "string", True, "Unique inventory record ID"),
        CanonicalFieldSpec("sku", "string", True, "Sellable SKU"),
        CanonicalFieldSpec("location_code", "string", True, "Store or warehouse code"),
        CanonicalFieldSpec("on_hand", "int", True, "Physical on-hand quantity (>= 0)"),
        CanonicalFieldSpec("reserved", "int", False, "Active reserved quantity (>= 0)"),
        CanonicalFieldSpec("allocated", "int", False, "Allocated quantity (>= 0)"),
        CanonicalFieldSpec("safety_stock", "int", False, "Safety stock buffer (>= 0)"),
        CanonicalFieldSpec("source_updated_at", "datetime", True, "Inventory snapshot timestamp"),
    ],
    "prices": [
        CanonicalFieldSpec("source_record_id", "string", True, "Unique price record ID"),
        CanonicalFieldSpec("sku", "string", True, "Sellable SKU"),
        CanonicalFieldSpec("channel_code", "string", True, "Sales channel code"),
        CanonicalFieldSpec("currency", "string", True, "ISO-4217 3-letter currency"),
        CanonicalFieldSpec("list_price", "decimal", True, "Base list price (> 0)"),
        CanonicalFieldSpec("sale_price", "decimal", False, "Effective selling price (>= 0)"),
        CanonicalFieldSpec("cost_basis", "decimal", False, "Unit cost basis (>= 0)"),
        CanonicalFieldSpec("effective_from", "datetime", False, "Price effective start UTC"),
        CanonicalFieldSpec("effective_to", "datetime", False, "Price effective end UTC"),
        CanonicalFieldSpec("source_updated_at", "datetime", True, "Price last-updated timestamp"),
    ],
    "promotions": [
        CanonicalFieldSpec("source_record_id", "string", True, "Unique promotion ID"),
        CanonicalFieldSpec("code", "string", True, "Promotion code"),
        CanonicalFieldSpec("name", "string", True, "Promotion title"),
        CanonicalFieldSpec(
            "discount_type", "string", True, "percentage | fixed_amount | bundle"
        ),
        CanonicalFieldSpec("discount_value", "decimal", True, "Discount magnitude (> 0)"),
        CanonicalFieldSpec("stackable", "bool", False, "Whether promotion can stack"),
        CanonicalFieldSpec("priority", "int", False, "Application priority"),
        CanonicalFieldSpec("starts_at", "datetime", False, "Promotion start UTC"),
        CanonicalFieldSpec("ends_at", "datetime", False, "Promotion end UTC"),
        CanonicalFieldSpec("source_updated_at", "datetime", True, "Promotion last-updated time"),
    ],
    "coupons": [
        CanonicalFieldSpec("source_record_id", "string", True, "Unique coupon ID"),
        CanonicalFieldSpec("code", "string", True, "Redeemable coupon code"),
        CanonicalFieldSpec("promotion_code", "string", True, "Linked promotion code"),
        CanonicalFieldSpec("max_uses", "int", False, "Total redemption cap"),
        CanonicalFieldSpec("per_customer_limit", "int", False, "Per-customer redemption cap"),
        CanonicalFieldSpec("single_use", "bool", False, "Whether single-use"),
        CanonicalFieldSpec("expires_at", "datetime", False, "Coupon expiration UTC"),
        CanonicalFieldSpec("source_updated_at", "datetime", False, "Coupon last-updated time"),
    ],
    "orders": [
        CanonicalFieldSpec("source_order_id", "string", True, "Source order identifier"),
        CanonicalFieldSpec("channel_code", "string", True, "Sales channel code"),
        CanonicalFieldSpec("location_code", "string", False, "Fulfillment location code"),
        CanonicalFieldSpec("currency", "string", True, "ISO-4217 currency"),
        CanonicalFieldSpec("subtotal", "decimal", True, "Order subtotal"),
        CanonicalFieldSpec("discount_total", "decimal", False, "Total discount applied"),
        CanonicalFieldSpec("tax_total", "decimal", False, "Tax amount"),
        CanonicalFieldSpec("total", "decimal", True, "Order grand total"),
        CanonicalFieldSpec("status", "string", True, "Order status"),
        CanonicalFieldSpec("ordered_at", "datetime", True, "Order placed timestamp UTC"),
        CanonicalFieldSpec("lines", "json", False, "Optional JSON array of order lines"),
    ],
    "returns": [
        CanonicalFieldSpec("source_return_id", "string", True, "Source return identifier"),
        CanonicalFieldSpec("source_order_id", "string", True, "Original source order ID"),
        CanonicalFieldSpec("sku", "string", True, "Returned SKU"),
        CanonicalFieldSpec("quantity", "int", True, "Returned quantity (> 0)"),
        CanonicalFieldSpec("reason", "string", False, "Return reason"),
        CanonicalFieldSpec("status", "string", False, "Return status"),
        CanonicalFieldSpec("returned_at", "datetime", True, "Return timestamp UTC"),
    ],
    "refunds": [
        CanonicalFieldSpec("source_refund_id", "string", True, "Source refund identifier"),
        CanonicalFieldSpec("source_order_id", "string", True, "Original source order ID"),
        CanonicalFieldSpec("source_return_id", "string", False, "Related return ID"),
        CanonicalFieldSpec("amount", "decimal", True, "Refund amount (> 0)"),
        CanonicalFieldSpec("currency", "string", True, "ISO-4217 currency"),
        CanonicalFieldSpec("status", "string", True, "Refund status"),
        CanonicalFieldSpec("refunded_at", "datetime", True, "Refund timestamp UTC"),
    ],
    "loyalty_accounts": [
        CanonicalFieldSpec("source_account_id", "string", True, "Source loyalty account ID"),
        CanonicalFieldSpec("external_customer_ref", "string", True, "Pseudonymous customer ref"),
        CanonicalFieldSpec("points_balance", "int", True, "Current points balance (>= 0)"),
        CanonicalFieldSpec("tier", "string", False, "Loyalty tier"),
        CanonicalFieldSpec("source_updated_at", "datetime", False, "Account updated UTC"),
    ],
    "loyalty_entries": [
        CanonicalFieldSpec("source_entry_id", "string", True, "Source loyalty ledger entry ID"),
        CanonicalFieldSpec("external_customer_ref", "string", True, "Pseudonymous customer ref"),
        CanonicalFieldSpec("source_order_id", "string", False, "Related order ID"),
        CanonicalFieldSpec("entry_type", "string", True, "earn | redeem | reverse | adjust"),
        CanonicalFieldSpec("points_delta", "int", True, "Signed integer points change"),
        CanonicalFieldSpec("occurred_at", "datetime", True, "Entry timestamp UTC"),
    ],
}


def parse_decimal_value(raw: Any) -> Decimal:
    """Parse monetary decimal safely without binary float intermediates."""
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Missing decimal value")
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, float):
        return Decimal(str(raw))
    cleaned = str(raw).strip().replace(",", "")
    if not cleaned:
        raise ValueError("Empty decimal value")
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value: {raw!r}") from exc


def parse_int_value(raw: Any) -> int:
    """Parse integer value strictly."""
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Missing integer value")
    if isinstance(raw, int):
        return raw
    cleaned = str(raw).strip()
    if not cleaned:
        raise ValueError("Empty integer value")
    try:
        dec = Decimal(cleaned)
        if dec != dec.to_integral_value():
            raise ValueError(f"Expected whole integer, got {raw!r}")
        return int(dec)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid integer value: {raw!r}") from exc


def parse_bool_value(raw: Any) -> bool:
    """Parse boolean strings/values explicitly."""
    if isinstance(raw, bool):
        return raw
    if raw is None:
        raise ValueError("Missing boolean value")
    cleaned = str(raw).strip().lower()
    if cleaned in {"true", "1", "yes", "y"}:
        return True
    if cleaned in {"false", "0", "no", "n"}:
        return False
    raise ValueError(f"Invalid boolean value: {raw!r}")


def parse_utc_datetime(raw: Any) -> datetime:
    """Parse ISO-8601 datetime string or datetime object into UTC-aware datetime."""
    if isinstance(raw, datetime):
        return raw.astimezone(UTC) if raw.tzinfo else raw.replace(tzinfo=UTC)
    if raw is None:
        raise ValueError("Missing timestamp")
    cleaned = str(raw).strip()
    if not cleaned:
        raise ValueError("Empty timestamp")
    if cleaned.endswith("Z"):
        cleaned = f"{cleaned[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {raw!r}") from exc
    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def validate_canonical_record(
    canonical_domain: CanonicalDomain, normalized_record: dict[str, Any]
) -> NormalizedResult:
    """Validate and coerce normalized fields against canonical domain schema."""
    specs = CANONICAL_DOMAIN_SPECS[canonical_domain]
    issues: list[ValidationIssue] = []
    coerced: dict[str, Any] = {}

    for spec in specs:
        raw_val = normalized_record.get(spec.name)
        is_empty = raw_val is None or (isinstance(raw_val, str) and not raw_val.strip())
        if is_empty:
            if spec.required:
                issues.append(
                    ValidationIssue(
                        field_name=spec.name,
                        error_code="MISSING_REQUIRED_FIELD",
                        message=f"Required field '{spec.name}' is missing or empty.",
                    )
                )
            else:
                coerced[spec.name] = None
            continue

        try:
            if spec.field_type == "string":
                val_str = str(raw_val).strip()
                if spec.name == "currency":
                    val_str = val_str.upper()
                    if len(val_str) != 3 or not val_str.isalpha():
                        raise ValueError("Currency must be a 3-letter ISO-4217 code.")
                coerced[spec.name] = val_str
            elif spec.field_type == "decimal":
                dec = parse_decimal_value(raw_val)
                if dec < Decimal("0"):
                    raise ValueError("Monetary value cannot be negative.")
                coerced[spec.name] = dec
            elif spec.field_type == "int":
                num = parse_int_value(raw_val)
                non_negative_int_fields = {
                    "on_hand",
                    "reserved",
                    "allocated",
                    "safety_stock",
                    "points_balance",
                }
                if spec.name in non_negative_int_fields and num < 0:
                    raise ValueError("Quantity/balance cannot be negative.")
                if spec.name == "quantity" and num <= 0:
                    raise ValueError("Return quantity must be greater than zero.")
                coerced[spec.name] = num
            elif spec.field_type == "bool":
                coerced[spec.name] = parse_bool_value(raw_val)
            elif spec.field_type == "datetime":
                coerced[spec.name] = parse_utc_datetime(raw_val)
            elif spec.field_type == "json":
                coerced[spec.name] = raw_val
            else:
                coerced[spec.name] = raw_val
        except ValueError as exc:
            issues.append(
                ValidationIssue(
                    field_name=spec.name,
                    error_code="INVALID_FIELD_VALUE",
                    message=str(exc),
                )
            )

    if canonical_domain == "promotions" and not issues:
        dtype = str(coerced.get("discount_type", "")).lower()
        if dtype not in {"percentage", "fixed_amount", "bundle"}:
            issues.append(
                ValidationIssue(
                    field_name="discount_type",
                    error_code="INVALID_ENUM",
                    message="discount_type must be percentage, fixed_amount, or bundle.",
                )
            )
        else:
            coerced["discount_type"] = dtype

    if canonical_domain == "loyalty_entries" and not issues:
        etype = str(coerced.get("entry_type", "")).lower()
        if etype not in {"earn", "redeem", "reverse", "adjust"}:
            issues.append(
                ValidationIssue(
                    field_name="entry_type",
                    error_code="INVALID_ENUM",
                    message="entry_type must be earn, redeem, reverse, or adjust.",
                )
            )
        else:
            coerced["entry_type"] = etype

    return NormalizedResult(
        ok=len(issues) == 0,
        canonical_record=coerced if not issues else None,
        issues=issues,
    )
