import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from commerce.enums import (
    OrderStatus,
    PaymentStatus,
    ReturnStatus,
    ShipmentStatus,
)

from commerce.models.order import Order
from commerce.models.payment import Payment
from commerce.models.return_request import ReturnRequest
from commerce.models.shipment import Shipment

from commerce.schemas.return_request import (
    ReturnEligibilityResponse,
    ReturnRequestCreate,
    ReturnRequestListResponse,
    ReturnRequestResponse,
    ReturnStatusUpdate,
)


RETURN_WINDOW_DAYS = 7


ALLOWED_RETURN_TRANSITIONS = {
    ReturnStatus.REQUESTED: {
        ReturnStatus.APPROVED,
        ReturnStatus.REJECTED,
        ReturnStatus.CANCELLED,
    },

    ReturnStatus.APPROVED: {
        ReturnStatus.PICKUP_SCHEDULED,
        ReturnStatus.CANCELLED,
    },

    ReturnStatus.PICKUP_SCHEDULED: {
        ReturnStatus.PICKED_UP,
        ReturnStatus.CANCELLED,
    },

    ReturnStatus.PICKED_UP: {
        ReturnStatus.RECEIVED,
    },

    ReturnStatus.RECEIVED: {
        ReturnStatus.INSPECTION_PASSED,
        ReturnStatus.INSPECTION_FAILED,
    },

    ReturnStatus.INSPECTION_PASSED: set(),

    ReturnStatus.INSPECTION_FAILED: set(),

    ReturnStatus.COMPLETED: set(),

    ReturnStatus.REJECTED: set(),

    ReturnStatus.CANCELLED: set(),
}


def _not_found(message: str):

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=message,
    )


def _conflict(message: str):

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=message,
    )


def _get_order(
    db: Session,
    order_id: UUID,
    lock: bool = False,
) -> Order:

    statement = select(Order).where(
        Order.id == order_id
    )

    if lock:
        statement = statement.with_for_update()

    order = db.scalar(statement)

    if order is None:
        _not_found("Order not found.")

    return order


def _get_return_request(
    db: Session,
    return_id: UUID,
    lock: bool = False,
) -> ReturnRequest:

    statement = select(ReturnRequest).where(
        ReturnRequest.id == return_id
    )

    if lock:
        statement = statement.with_for_update()

    return_request = db.scalar(statement)

    if return_request is None:
        _not_found("Return request not found.")

    return return_request


def _commit_return(
    db: Session,
    return_request: ReturnRequest,
) -> ReturnRequestResponse:

    try:
        db.commit()

    except IntegrityError:

        db.rollback()

        _conflict(
            "Return operation conflicts with an existing record."
        )

    db.refresh(return_request)

    return ReturnRequestResponse.model_validate(
        return_request
    )


def _generate_return_number() -> str:

    date_part = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d")

    unique_part = uuid.uuid4().hex[:16].upper()

    return f"RET-{date_part}-{unique_part}"


def check_return_eligibility(
    db: Session,
    order_id: UUID,
) -> ReturnEligibilityResponse:

    order = _get_order(
        db,
        order_id,
    )

    if order.order_status != OrderStatus.DELIVERED:

        return ReturnEligibilityResponse(
            order_id=order.id,
            eligible=False,
            reason="Only delivered orders can be returned.",
        )

    shipment = db.scalar(
        select(Shipment).where(
            Shipment.order_id == order.id,
            Shipment.shipment_status
            == ShipmentStatus.DELIVERED,
        )
    )

    if shipment is None or shipment.delivered_at is None:

        return ReturnEligibilityResponse(
            order_id=order.id,
            eligible=False,
            reason="Delivery confirmation is unavailable.",
        )

    delivered_at = shipment.delivered_at

    return_deadline = delivered_at + timedelta(
        days=RETURN_WINDOW_DAYS
    )

    def result(
        eligible: bool,
        reason: str,
    ) -> ReturnEligibilityResponse:

        return ReturnEligibilityResponse(
            order_id=order.id,
            eligible=eligible,
            reason=reason,
            delivered_at=delivered_at,
            return_deadline=return_deadline,
        )

    if datetime.now(timezone.utc) > return_deadline:

        return result(
            False,
            "The return window has expired.",
        )

    existing_return = db.scalar(
        select(ReturnRequest.id).where(
            ReturnRequest.order_id == order.id
        )
    )

    if existing_return is not None:

        return result(
            False,
            "A return request already exists for this order.",
        )

    payment = db.scalar(
        select(Payment.id).where(
            Payment.order_id == order.id,
            Payment.payment_status == PaymentStatus.SUCCESS,
            Payment.amount == order.total_amount,
        )
    )

    if payment is None:

        return result(
            False,
            "A successful payment is required.",
        )

    return result(
        True,
        "Order is eligible for return.",
    )


def create_return_request(
    db: Session,
    payload: ReturnRequestCreate,
) -> ReturnRequestResponse:

    order = _get_order(
        db,
        payload.order_id,
        lock=True,
    )

    eligibility = check_return_eligibility(
        db,
        order.id,
    )

    if not eligibility.eligible:
        _conflict(eligibility.reason)

    return_request = ReturnRequest(
        id=uuid.uuid4(),
        order_id=order.id,
        return_number=_generate_return_number(),
        return_reason=payload.return_reason,
        return_status=ReturnStatus.REQUESTED,
        description=payload.description,
    )

    db.add(return_request)

    return _commit_return(
        db,
        return_request,
    )


def get_return_request(
    db: Session,
    return_id: UUID,
) -> ReturnRequestResponse:

    return_request = _get_return_request(
        db,
        return_id,
    )

    return ReturnRequestResponse.model_validate(
        return_request
    )


def get_return_by_order(
    db: Session,
    order_id: UUID,
) -> ReturnRequestResponse:

    _get_order(db, order_id)

    return_request = db.scalar(
        select(ReturnRequest).where(
            ReturnRequest.order_id == order_id
        )
    )

    if return_request is None:

        _not_found(
            "No return request found for this order."
        )

    return ReturnRequestResponse.model_validate(
        return_request
    )


def list_return_requests(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    return_status: ReturnStatus | None = None,
    order_id: UUID | None = None,
) -> ReturnRequestListResponse:

    filters = []

    if return_status is not None:

        filters.append(
            ReturnRequest.return_status == return_status
        )

    if order_id is not None:

        filters.append(
            ReturnRequest.order_id == order_id
        )

    total = db.scalar(
        select(
            func.count(ReturnRequest.id)
        ).where(*filters)
    ) or 0

    statement = (
        select(ReturnRequest)
        .where(*filters)
        .order_by(
            ReturnRequest.created_at.desc(),
            ReturnRequest.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    returns = db.scalars(statement).all()

    return ReturnRequestListResponse(
        items=[
            ReturnRequestResponse.model_validate(item)
            for item in returns
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def update_return_status(
    db: Session,
    return_id: UUID,
    payload: ReturnStatusUpdate,
) -> ReturnRequestResponse:

    order_id = db.scalar(
        select(ReturnRequest.order_id).where(
            ReturnRequest.id == return_id
        )
    )

    if order_id is None:
        _not_found("Return request not found.")

    _get_order(
        db,
        order_id,
        lock=True,
    )

    return_request = _get_return_request(
        db,
        return_id,
        lock=True,
    )

    previous_status = return_request.return_status

    new_status = payload.return_status

    if previous_status == new_status:

        return ReturnRequestResponse.model_validate(
            return_request
        )

    if new_status not in ALLOWED_RETURN_TRANSITIONS[
        previous_status
    ]:

        _conflict(
            f"Cannot transition return from "
            f"{previous_status.value} "
            f"to {new_status.value}."
        )

    now = datetime.now(timezone.utc)

    if new_status == ReturnStatus.APPROVED:

        return_request.approved_at = now

    elif new_status == ReturnStatus.REJECTED:

        return_request.rejection_reason = payload.remarks

    elif new_status == ReturnStatus.PICKUP_SCHEDULED:

        if payload.pickup_scheduled_at <= now:

            _conflict(
                "Pickup must be scheduled for a future time."
            )

        return_request.pickup_scheduled_at = (
            payload.pickup_scheduled_at
        )

    elif new_status == ReturnStatus.PICKED_UP:

        return_request.picked_up_at = now

    elif new_status == ReturnStatus.RECEIVED:

        return_request.received_at = now

    elif new_status in {
        ReturnStatus.INSPECTION_PASSED,
        ReturnStatus.INSPECTION_FAILED,
    }:

        return_request.inspection_notes = payload.remarks

    return_request.return_status = new_status

    if payload.remarks is not None:

        return_request.remarks = payload.remarks

    return _commit_return(
        db,
        return_request,
    )