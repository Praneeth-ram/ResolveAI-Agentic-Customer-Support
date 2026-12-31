import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from commerce.enums import (
    PaymentMethod,
    PaymentStatus,
    RefundMethod,
    RefundSimulationScenario,
    RefundStatus,
    ReturnStatus,
)

from commerce.models.order import Order
from commerce.models.payment import Payment
from commerce.models.refund import Refund
from commerce.models.return_request import ReturnRequest

from commerce.schemas.refund import (
    RefundCreate,
    RefundListResponse,
    RefundResponse,
    RefundSimulationRequest,
)


REFUND_FAILURE_REASONS = {
    RefundSimulationScenario.BANK_SERVER_ERROR:
        "Banking service is temporarily unavailable.",

    RefundSimulationScenario.REFUND_DECLINED:
        "Refund was declined by the payment provider.",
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


def _get_refund(
    db: Session,
    refund_id: UUID,
    lock: bool = False,
) -> Refund:

    statement = select(Refund).where(
        Refund.id == refund_id
    )

    if lock:
        statement = statement.with_for_update()

    refund = db.scalar(statement)

    if refund is None:
        _not_found("Refund not found.")

    return refund


def _lock_return_request(
    db: Session,
    return_id: UUID,
) -> ReturnRequest:

    order_id = db.scalar(
        select(ReturnRequest.order_id).where(
            ReturnRequest.id == return_id
        )
    )

    if order_id is None:
        _not_found("Return request not found.")

    order = db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
    )

    if order is None:
        _not_found("Order not found.")

    return_request = db.scalar(
        select(ReturnRequest)
        .where(ReturnRequest.id == return_id)
        .with_for_update()
    )

    if return_request is None:
        _not_found("Return request not found.")

    return return_request


def _lock_refund_context(
    db: Session,
    refund_id: UUID,
) -> tuple[Refund, ReturnRequest]:

    return_id = db.scalar(
        select(Refund.return_request_id).where(
            Refund.id == refund_id
        )
    )

    if return_id is None:
        _not_found("Refund not found.")

    return_request = _lock_return_request(
        db,
        return_id,
    )

    refund = _get_refund(
        db,
        refund_id,
        lock=True,
    )

    return refund, return_request


def _commit_refund(
    db: Session,
    refund: Refund,
) -> RefundResponse:

    try:
        db.commit()

    except IntegrityError:

        db.rollback()

        _conflict(
            "Refund operation conflicts with an existing record."
        )

    db.refresh(refund)

    return RefundResponse.model_validate(refund)


def _generate_refund_number() -> str:

    date_part = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d")

    unique_part = uuid.uuid4().hex[:16].upper()

    return f"REF-{date_part}-{unique_part}"


def _get_by_idempotency_key(
    db: Session,
    idempotency_key: str,
) -> Refund | None:

    return db.scalar(
        select(Refund).where(
            Refund.idempotency_key == idempotency_key
        )
    )


def _create_refund_record(
    db: Session,
    return_request: ReturnRequest,
    idempotency_key: str,
) -> RefundResponse:

    existing_refund = _get_by_idempotency_key(
        db,
        idempotency_key,
    )

    if existing_refund is not None:

        if (
            existing_refund.return_request_id
            != return_request.id
        ):

            _conflict(
                "Idempotency key has already been used "
                "for a different return request."
            )

        return RefundResponse.model_validate(
            existing_refund
        )

    if (
        return_request.return_status
        != ReturnStatus.INSPECTION_PASSED
    ):

        _conflict(
            "Refund requires a successfully inspected return."
        )

    payment = db.scalar(
        select(Payment)
        .where(
            Payment.order_id == return_request.order_id,
            Payment.payment_status == PaymentStatus.SUCCESS,
        )
        .with_for_update()
    )

    if payment is None:

        _conflict(
            "No successful payment found for this order."
        )

    successful_refund = db.scalar(
        select(Refund.id).where(
            Refund.payment_id == payment.id,
            Refund.refund_status == RefundStatus.SUCCESS,
        )
    )

    if successful_refund is not None:

        _conflict(
            "This payment has already been refunded."
        )

    active_refund = db.scalar(
        select(Refund.id).where(
            Refund.payment_id == payment.id,
            Refund.refund_status.in_(
                [
                    RefundStatus.PENDING,
                    RefundStatus.PROCESSING,
                ]
            ),
        )
    )

    if active_refund is not None:

        _conflict(
            "An active refund already exists."
        )

    last_attempt = db.scalar(
        select(
            func.max(Refund.attempt_number)
        ).where(
            Refund.return_request_id == return_request.id
        )
    )

    refund_method = (
        RefundMethod.BANK_TRANSFER
        if payment.payment_method
        == PaymentMethod.CASH_ON_DELIVERY
        else RefundMethod.ORIGINAL_PAYMENT_METHOD
    )

    refund = Refund(
        id=uuid.uuid4(),
        return_request_id=return_request.id,
        payment_id=payment.id,
        refund_number=_generate_refund_number(),
        refund_method=refund_method,
        refund_status=RefundStatus.PENDING,
        amount=payment.amount,
        currency=payment.currency,
        attempt_number=(last_attempt or 0) + 1,
        idempotency_key=idempotency_key,
    )

    db.add(refund)

    return _commit_refund(
        db,
        refund,
    )


def create_refund(
    db: Session,
    payload: RefundCreate,
    idempotency_key: str,
) -> RefundResponse:

    return_request = _lock_return_request(
        db,
        payload.return_request_id,
    )

    return _create_refund_record(
        db=db,
        return_request=return_request,
        idempotency_key=idempotency_key,
    )


def get_refund(
    db: Session,
    refund_id: UUID,
) -> RefundResponse:

    refund = _get_refund(
        db,
        refund_id,
    )

    return RefundResponse.model_validate(refund)


def get_refunds_by_return(
    db: Session,
    return_id: UUID,
) -> list[RefundResponse]:

    return_request = db.get(
        ReturnRequest,
        return_id,
    )

    if return_request is None:
        _not_found("Return request not found.")

    statement = (
        select(Refund)
        .where(
            Refund.return_request_id == return_id
        )
        .order_by(
            Refund.attempt_number.asc()
        )
    )

    refunds = db.scalars(statement).all()

    return [
        RefundResponse.model_validate(refund)
        for refund in refunds
    ]


def get_refunds_by_order(
    db: Session,
    order_id: UUID,
) -> list[RefundResponse]:

    if db.get(Order, order_id) is None:
        _not_found("Order not found.")

    statement = (
        select(Refund)
        .join(
            ReturnRequest,
            Refund.return_request_id == ReturnRequest.id,
        )
        .where(
            ReturnRequest.order_id == order_id
        )
        .order_by(
            Refund.attempt_number.asc()
        )
    )

    refunds = db.scalars(statement).all()

    return [
        RefundResponse.model_validate(refund)
        for refund in refunds
    ]


def list_refunds(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    refund_status: RefundStatus | None = None,
    payment_id: UUID | None = None,
) -> RefundListResponse:

    filters = []

    if refund_status is not None:

        filters.append(
            Refund.refund_status == refund_status
        )

    if payment_id is not None:

        filters.append(
            Refund.payment_id == payment_id
        )

    total = db.scalar(
        select(
            func.count(Refund.id)
        ).where(*filters)
    ) or 0

    statement = (
        select(Refund)
        .where(*filters)
        .order_by(
            Refund.created_at.desc(),
            Refund.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    refunds = db.scalars(statement).all()

    return RefundListResponse(
        items=[
            RefundResponse.model_validate(refund)
            for refund in refunds
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def process_refund(
    db: Session,
    refund_id: UUID,
) -> RefundResponse:

    refund, return_request = _lock_refund_context(
        db,
        refund_id,
    )

    if refund.refund_status == RefundStatus.PROCESSING:

        return RefundResponse.model_validate(refund)

    if refund.refund_status != RefundStatus.PENDING:

        _conflict(
            "Only pending refunds can be processed."
        )

    if (
        return_request.return_status
        != ReturnStatus.INSPECTION_PASSED
    ):

        _conflict(
            "Return request is not eligible for refund."
        )

    refund.refund_status = RefundStatus.PROCESSING

    refund.transaction_id = (
        f"RFTXN-{uuid.uuid4().hex.upper()}"
    )

    return _commit_refund(
        db,
        refund,
    )


def simulate_refund(
    db: Session,
    refund_id: UUID,
    payload: RefundSimulationRequest,
) -> RefundResponse:

    refund, return_request = _lock_refund_context(
        db,
        refund_id,
    )

    if (
        refund.refund_status == RefundStatus.SUCCESS
        and payload.scenario
        == RefundSimulationScenario.SUCCESS
    ):

        return RefundResponse.model_validate(refund)

    if refund.refund_status != RefundStatus.PROCESSING:

        _conflict(
            "Only processing refunds can be simulated."
        )

    if (
        return_request.return_status
        != ReturnStatus.INSPECTION_PASSED
    ):

        _conflict(
            "Return request is not eligible for refund."
        )

    scenario = payload.scenario

    if scenario == RefundSimulationScenario.SUCCESS:

        now = datetime.now(timezone.utc)

        refund.refund_status = RefundStatus.SUCCESS

        refund.processed_at = now

        refund.failure_code = None

        refund.failure_reason = None

        return_request.return_status = ReturnStatus.COMPLETED

        return_request.completed_at = now

    elif (
        scenario
        == RefundSimulationScenario.TRANSACTION_TIMEOUT
    ):

        refund.failure_code = scenario.value

        refund.failure_reason = (
            "Refund outcome is uncertain. "
            "Awaiting provider confirmation."
        )

    else:

        refund.refund_status = RefundStatus.FAILED

        refund.failure_code = scenario.value

        refund.failure_reason = (
            REFUND_FAILURE_REASONS[scenario]
        )

    return _commit_refund(
        db,
        refund,
    )


def retry_refund(
    db: Session,
    refund_id: UUID,
    idempotency_key: str,
) -> RefundResponse:

    previous_refund, return_request = _lock_refund_context(
        db,
        refund_id,
    )

    existing_refund = _get_by_idempotency_key(
        db,
        idempotency_key,
    )

    if existing_refund is not None:

        if (
            existing_refund.return_request_id
            != return_request.id
            or existing_refund.attempt_number
            <= previous_refund.attempt_number
        ):

            _conflict(
                "Invalid idempotency key for refund retry."
            )

        return RefundResponse.model_validate(
            existing_refund
        )

    if previous_refund.refund_status not in {
        RefundStatus.FAILED,
        RefundStatus.CANCELLED,
    }:

        _conflict(
            "Only failed or cancelled refunds can be retried."
        )

    return _create_refund_record(
        db=db,
        return_request=return_request,
        idempotency_key=idempotency_key,
    )


def cancel_refund(
    db: Session,
    refund_id: UUID,
    reason: str,
) -> RefundResponse:

    refund, _ = _lock_refund_context(
        db,
        refund_id,
    )

    if refund.refund_status == RefundStatus.CANCELLED:

        return RefundResponse.model_validate(refund)

    if refund.refund_status != RefundStatus.PENDING:

        _conflict(
            "Only pending refunds can be cancelled."
        )

    refund.refund_status = RefundStatus.CANCELLED

    refund.failure_code = "REFUND_CANCELLED"

    refund.failure_reason = reason

    return _commit_refund(
        db,
        refund,
    )