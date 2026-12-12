from typing import Literal

from fastapi import HTTPException

FeeStatus = Literal["pending", "partially_paid", "paid", "cancelled"]
ALLOWED_FEE_STATUSES: tuple[FeeStatus, ...] = (
    "pending",
    "partially_paid",
    "paid",
    "cancelled",
)


def compute_fee_status(already_paid: int, fee_amount: int) -> FeeStatus:
    """Derive the authoritative fee_status from total SUCCESS payments and fee_amount."""
    if already_paid >= fee_amount:
        return "paid"
    if already_paid > 0:
        return "partially_paid"
    return "pending"


def validate_fee_patch(
    current_status: str,
    current_amount: int,
    already_paid: int,
    requested_amount: int | None,
    requested_status: str | None,
) -> tuple[int, str]:
    """Validate an admin PATCH against the fee state machine and payment balance."""
    if current_status in {"paid", "cancelled"}:
        if requested_amount is not None and requested_amount != current_amount:
            raise HTTPException(
                409,
                detail=f"Cannot modify fee_amount on a {current_status} fee",
            )
        if requested_status is not None and requested_status != current_status:
            raise HTTPException(
                409,
                detail=f"Cannot transition fee_status from {current_status} to {requested_status}",
            )
        return current_amount, current_status

    next_amount = requested_amount if requested_amount is not None else current_amount
    if next_amount < already_paid:
        raise HTTPException(
            409,
            detail=f"fee_amount of {next_amount} cannot be less than already paid total of {already_paid}",
        )

    if requested_status == "cancelled":
        if already_paid > 0:
            raise HTTPException(
                409,
                detail="Cannot cancel a fee that already has payments",
            )
        return next_amount, "cancelled"

    derived_status = compute_fee_status(already_paid, next_amount)
    if requested_status is not None and requested_status != derived_status:
        raise HTTPException(
            409,
            detail=f"Requested fee_status '{requested_status}' conflicts with payment balance status '{derived_status}'",
        )
    return next_amount, derived_status
