import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from commerce.enums import (
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    PaymentSimulationScenario,
)
from commerce.models.order import Order
from commerce.models.payment import Payment
from commerce.models.payment_status_history import (
    PaymentStatusHistory,
)
from commerce.schemas.payment import (
    PaymentCreate,
    PaymentListResponse,
    PaymentResponse,
    PaymentRetry,
    PaymentSimulationRequest,
    PaymentStatusHistoryResponse,
)


ALLOWED_PAYMENT_TRANSITIONS = {
    PaymentStatus.PENDING: {
        PaymentStatus.PROCESSING,
        PaymentStatus.CANCELLED,
    },
    PaymentStatus.PROCESSING: {
        PaymentStatus.SUCCESS,
        PaymentStatus.FAILED,
        PaymentStatus.CANCELLED,
    },
    PaymentStatus.SUCCESS: set(),
    PaymentStatus.FAILED: set(),
    PaymentStatus.CANCELLED: set(),
}


FAILURE_REASONS = {
    PaymentSimulationScenario.INSUFFICIENT_FUNDS:
        "Insufficient account balance.",

    PaymentSimulationScenario.BANK_SERVER_ERROR:
        "Banking service is temporarily unavailable.",

    PaymentSimulationScenario.PAYMENT_DECLINED:
        "The payment provider declined the transaction.",

    PaymentSimulationScenario.AUTHENTICATION_FAILED:
        "Payment authentication failed.",

    PaymentSimulationScenario.LIMIT_EXCEEDED:
        "The transaction limit has been exceeded.",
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


def _get_payment(
    db: Session,
    payment_id: UUID,
    lock: bool = False,
) -> Payment:

    statement = select(Payment).where(
        Payment.id == payment_id
    )

    if lock:
        statement = statement.with_for_update()

    payment = db.scalar(statement)

    if payment is None:
        _not_found("Payment not found.")

    return payment


def _lock_payment_and_order(
    db: Session,
    payment_id: UUID,
) -> tuple[Payment, Order]:

    order_id = db.scalar(
        select(Payment.order_id).where(
            Payment.id == payment_id
        )
    )

    if order_id is None:
        _not_found("Payment not found.")

    order = _get_order(
        db,
        order_id,
        lock=True,
    )

    payment = _get_payment(
        db,
        payment_id,
        lock=True,
    )

    return payment, order


def _get_by_idempotency_key(
    db: Session,
    idempotency_key: str,
) -> Payment | None:

    return db.scalar(
        select(Payment).where(
            Payment.idempotency_key == idempotency_key
        )
    )


def _validate_idempotent_request(
    payment: Payment,
    order_id: UUID,
    payment_method: PaymentMethod,
) -> None:

    if (
        payment.order_id != order_id
        or payment.payment_method != payment_method
    ):
        _conflict(
            "Idempotency key has already been used "
            "with different payment parameters."
        )


def _add_status_history(
    db: Session,
    payment: Payment,
    previous_status: PaymentStatus | None,
    new_status: PaymentStatus,
    reason: str | None = None,
) -> None:

    history = PaymentStatusHistory(
        payment_id=payment.id,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
    )

    db.add(history)


def _transition_payment(
    db: Session,
    payment: Payment,
    new_status: PaymentStatus,
    reason: str | None = None,
) -> None:

    previous_status = payment.payment_status

    allowed_statuses = ALLOWED_PAYMENT_TRANSITIONS[
        previous_status
    ]

    if new_status not in allowed_statuses:
        _conflict(
            f"Cannot transition payment from "
            f"{previous_status.value} "
            f"to {new_status.value}."
        )

    payment.payment_status = new_status

    _add_status_history(
        db=db,
        payment=payment,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
    )


def _commit_payment(
    db: Session,
    payment: Payment,
) -> PaymentResponse:

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        _conflict(
            "Payment operation conflicts with "
            "an existing transaction."
        )

    db.refresh(payment)

    return PaymentResponse.model_validate(payment)


def _create_payment_record(
    db: Session,
    order: Order,
    payment_method: PaymentMethod,
    idempotency_key: str,
) -> PaymentResponse:

    existing_payment = _get_by_idempotency_key(
        db,
        idempotency_key,
    )

    if existing_payment is not None:

        _validate_idempotent_request(
            existing_payment,
            order.id,
            payment_method,
        )

        return PaymentResponse.model_validate(
            existing_payment
        )

    if order.order_status == OrderStatus.CANCELLED:
        _conflict(
            "Cannot initiate payment for a cancelled order."
        )

    if order.total_amount <= 0:
        _conflict(
            "Order total must be greater than zero."
        )

    successful_payment = db.scalar(
        select(Payment).where(
            Payment.order_id == order.id,
            Payment.payment_status == PaymentStatus.SUCCESS,
        )
    )

    if successful_payment is not None:
        _conflict(
            "This order has already been paid."
        )

    active_payment = db.scalar(
        select(Payment).where(
            Payment.order_id == order.id,
            Payment.payment_status.in_(
                [
                    PaymentStatus.PENDING,
                    PaymentStatus.PROCESSING,
                ]
            ),
        )
    )

    if active_payment is not None:
        _conflict(
            "An active payment already exists "
            "for this order."
        )

    last_attempt = db.scalar(
        select(
            func.max(Payment.attempt_number)
        ).where(
            Payment.order_id == order.id
        )
    )

    payment = Payment(
        id=uuid.uuid4(),
        order_id=order.id,
        payment_method=payment_method,
        payment_status=PaymentStatus.PENDING,
        amount=order.total_amount,
        currency="INR",
        attempt_number=(last_attempt or 0) + 1,
        idempotency_key=idempotency_key,
    )

    db.add(payment)

    _add_status_history(
        db=db,
        payment=payment,
        previous_status=None,
        new_status=PaymentStatus.PENDING,
        reason="Payment initiated.",
    )

    return _commit_payment(
        db,
        payment,
    )


def create_payment(
    db: Session,
    payload: PaymentCreate,
    idempotency_key: str,
) -> PaymentResponse:

    order = _get_order(
        db,
        payload.order_id,
        lock=True,
    )

    return _create_payment_record(
        db=db,
        order=order,
        payment_method=payload.payment_method,
        idempotency_key=idempotency_key,
    )


def get_payment(
    db: Session,
    payment_id: UUID,
) -> PaymentResponse:

    payment = _get_payment(
        db,
        payment_id,
    )

    return PaymentResponse.model_validate(payment)


def list_payments(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    payment_status: PaymentStatus | None = None,
    payment_method: PaymentMethod | None = None,
    order_id: UUID | None = None,
) -> PaymentListResponse:

    filters = []

    if payment_status is not None:
        filters.append(
            Payment.payment_status == payment_status
        )

    if payment_method is not None:
        filters.append(
            Payment.payment_method == payment_method
        )

    if order_id is not None:
        filters.append(
            Payment.order_id == order_id
        )

    total = db.scalar(
        select(func.count(Payment.id)).where(
            *filters
        )
    ) or 0

    statement = (
        select(Payment)
        .where(*filters)
        .order_by(Payment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    payments = db.scalars(statement).all()

    return PaymentListResponse(
        items=[
            PaymentResponse.model_validate(payment)
            for payment in payments
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_order_payments(
    db: Session,
    order_id: UUID,
) -> list[PaymentResponse]:

    _get_order(db, order_id)

    statement = (
        select(Payment)
        .where(Payment.order_id == order_id)
        .order_by(Payment.attempt_number.asc())
    )

    payments = db.scalars(statement).all()

    return [
        PaymentResponse.model_validate(payment)
        for payment in payments
    ]


def process_payment(
    db: Session,
    payment_id: UUID,
) -> PaymentResponse:

    payment, order = _lock_payment_and_order(
        db,
        payment_id,
    )

    if order.order_status == OrderStatus.CANCELLED:
        _conflict(
            "Cannot process payment for a cancelled order."
        )

    if (
        payment.payment_method
        == PaymentMethod.CASH_ON_DELIVERY
        and order.order_status != OrderStatus.DELIVERED
    ):
        _conflict(
            "Cash on delivery can only be collected "
            "after order delivery."
        )

    if payment.payment_status == PaymentStatus.PROCESSING:
        return PaymentResponse.model_validate(payment)

    _transition_payment(
        db=db,
        payment=payment,
        new_status=PaymentStatus.PROCESSING,
        reason="Payment processing started.",
    )

    payment.transaction_id = (
        f"TXN-{uuid.uuid4().hex.upper()}"
    )

    return _commit_payment(
        db,
        payment,
    )


def simulate_payment(
    db: Session,
    payment_id: UUID,
    payload: PaymentSimulationRequest,
) -> PaymentResponse:

    payment, order = _lock_payment_and_order(
        db,
        payment_id,
    )

    if (
        payment.payment_status == PaymentStatus.SUCCESS
        and payload.scenario
        == PaymentSimulationScenario.SUCCESS
    ):
        return PaymentResponse.model_validate(payment)

    if order.order_status == OrderStatus.CANCELLED:
        _conflict(
            "Cannot complete payment for a cancelled order."
        )

    if payment.payment_status != PaymentStatus.PROCESSING:
        _conflict(
            "Only processing payments can be simulated."
        )

    scenario = payload.scenario

    if scenario == PaymentSimulationScenario.SUCCESS:

        _transition_payment(
            db=db,
            payment=payment,
            new_status=PaymentStatus.SUCCESS,
            reason="Payment completed successfully.",
        )

        payment.paid_at = datetime.now(timezone.utc)
        payment.failure_code = None
        payment.failure_reason = None

    elif scenario in {
        PaymentSimulationScenario.TRANSACTION_TIMEOUT,
        PaymentSimulationScenario.AWAITING_CONFIRMATION,
    }:

        reason = (
            "Transaction timed out. "
            "Final payment outcome is not confirmed."
            if scenario
            == PaymentSimulationScenario.TRANSACTION_TIMEOUT
            else "Awaiting payment provider confirmation."
        )

        payment.failure_code = scenario.value
        payment.failure_reason = reason

        _add_status_history(
            db=db,
            payment=payment,
            previous_status=PaymentStatus.PROCESSING,
            new_status=PaymentStatus.PROCESSING,
            reason=reason,
        )

    else:

        failure_reason = FAILURE_REASONS[scenario]

        _transition_payment(
            db=db,
            payment=payment,
            new_status=PaymentStatus.FAILED,
            reason=failure_reason,
        )

        payment.failure_code = scenario.value
        payment.failure_reason = failure_reason

    return _commit_payment(
        db,
        payment,
    )


def retry_payment(
    db: Session,
    payment_id: UUID,
    payload: PaymentRetry,
    idempotency_key: str,
) -> PaymentResponse:

    previous_payment, order = _lock_payment_and_order(
        db,
        payment_id,
    )

    payment_method = (
        payload.payment_method
        or previous_payment.payment_method
    )

    existing_payment = _get_by_idempotency_key(
        db,
        idempotency_key,
    )

    if existing_payment is not None:

        _validate_idempotent_request(
            existing_payment,
            order.id,
            payment_method,
        )

        if (
            existing_payment.attempt_number
            <= previous_payment.attempt_number
        ):
            _conflict(
                "Use a new idempotency key for retry."
            )

        return PaymentResponse.model_validate(
            existing_payment
        )

    if previous_payment.payment_status not in {
        PaymentStatus.FAILED,
        PaymentStatus.CANCELLED,
    }:
        _conflict(
            "Only failed or cancelled payments "
            "can be retried."
        )

    return _create_payment_record(
        db=db,
        order=order,
        payment_method=payment_method,
        idempotency_key=idempotency_key,
    )


def cancel_payment(
    db: Session,
    payment_id: UUID,
    reason: str,
) -> PaymentResponse:

    payment, _ = _lock_payment_and_order(
        db,
        payment_id,
    )

    if payment.payment_status == PaymentStatus.CANCELLED:
        return PaymentResponse.model_validate(payment)

    if payment.payment_status == PaymentStatus.PROCESSING:
        _conflict(
            "Processing payments require reconciliation "
            "before cancellation."
        )

    _transition_payment(
        db=db,
        payment=payment,
        new_status=PaymentStatus.CANCELLED,
        reason=reason,
    )

    return _commit_payment(
        db,
        payment,
    )


def get_payment_history(
    db: Session,
    payment_id: UUID,
) -> list[PaymentStatusHistoryResponse]:

    _get_payment(
        db,
        payment_id,
    )

    statement = (
        select(PaymentStatusHistory)
        .where(
            PaymentStatusHistory.payment_id == payment_id
        )
        .order_by(
            PaymentStatusHistory.changed_at.asc(),
            PaymentStatusHistory.id.asc(),
        )
    )

    histories = db.scalars(statement).all()

    return [
        PaymentStatusHistoryResponse.model_validate(history)
        for history in histories
    ]