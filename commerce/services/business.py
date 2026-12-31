from decimal import Decimal
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from commerce.enums import (
    OrderStatus,
    PaymentStatus,
    ShipmentStatus,
    RefundStatus,
)
from commerce.models.customer import Customer
from commerce.models.order import Order
from commerce.models.payment import Payment
from commerce.models.shipment import Shipment
from commerce.models.return_request import ReturnRequest
from commerce.models.refund import Refund
from commerce.schemas.business import (
    BusinessOrderResponse,
    BusinessPaymentResponse,
    BusinessShipmentResponse,
    BusinessReturnResponse,
    BusinessRefundResponse,
    OrderSummaryResponse,
    OrderTrackingResponse,
    PaymentVerificationResponse,
    RefundTrackingResponse,
    CustomerOrderHistoryResponse,
    CancellationEligibilityResponse,
)
from commerce.schemas.return_request import (
    ReturnEligibilityResponse,
)
from commerce.services.return_request import (
    check_return_eligibility,
)

ZERO_AMOUNT = Decimal("0.00")

def _not_found(message: str):
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=message,
    )

def _get_order(
    db: Session,
    order_id: UUID,
) -> Order:
    order = db.get(
        Order,
        order_id,
    )
    if order is None:
        _not_found("Order not found.")
    return order

def _get_customer(
    db: Session,
    customer_id: UUID,
) -> Customer:
    customer = db.get(
        Customer,
        customer_id,
    )
    if customer is None:
        _not_found("Customer not found.")
    return customer

def _get_order_payments(
    db: Session,
    order_id: UUID,
) -> list[Payment]:
    statement = (
        select(Payment)
        .where(
            Payment.order_id == order_id
        )
        .order_by(
            Payment.attempt_number.desc(),
            Payment.created_at.desc(),
        )
    )
    return list(
        db.scalars(statement).all()
    )

def _get_order_shipment(
    db: Session,
    order_id: UUID,
) -> Shipment | None:
    statement = select(Shipment).where(
        Shipment.order_id == order_id
    )
    return db.scalar(statement)

def _get_order_return(
    db: Session,
    order_id: UUID,
) -> ReturnRequest | None:
    statement = select(ReturnRequest).where(
        ReturnRequest.order_id == order_id
    )
    return db.scalar(statement)

def _get_order_refunds(
    db: Session,
    order_id: UUID,
) -> list[Refund]:
    statement = (
        select(Refund)
        .join(
            ReturnRequest,
            Refund.return_request_id
            == ReturnRequest.id,
        )
        .where(
            ReturnRequest.order_id == order_id
        )
        .order_by(
            Refund.attempt_number.desc(),
            Refund.created_at.desc(),
        )
    )
    return list(
        db.scalars(statement).all()
    )

def _calculate_paid_amount(
    payments: list[Payment],
) -> Decimal:
    return sum(
        (
            payment.amount
            for payment in payments
            if payment.payment_status
            == PaymentStatus.SUCCESS
        ),
        ZERO_AMOUNT,
    )

def _calculate_refunded_amount(
    refunds: list[Refund],
) -> Decimal:
    return sum(
        (
            refund.amount
            for refund in refunds
            if refund.refund_status
            == RefundStatus.SUCCESS
        ),
        ZERO_AMOUNT,
    )

def get_order_summary(
    db: Session,
    order_id: UUID,
) -> OrderSummaryResponse:
    order = _get_order(
        db,
        order_id,
    )
    payments = _get_order_payments(
        db,
        order_id,
    )
    shipment = _get_order_shipment(
        db,
        order_id,
    )
    return_request = _get_order_return(
        db,
        order_id,
    )
    refunds = _get_order_refunds(
        db,
        order_id,
    )
    return OrderSummaryResponse(
        order=BusinessOrderResponse.model_validate(
            order
        ),
        payments=[
            BusinessPaymentResponse.model_validate(
                payment
            )
            for payment in payments
        ],
        shipment=(
            BusinessShipmentResponse.model_validate(
                shipment
            )
            if shipment is not None
            else None
        ),
        return_request=(
            BusinessReturnResponse.model_validate(
                return_request
            )
            if return_request is not None
            else None
        ),
        refunds=[
            BusinessRefundResponse.model_validate(
                refund
            )
            for refund in refunds
        ],
    )

def get_order_tracking(
    db: Session,
    order_id: UUID,
) -> OrderTrackingResponse:
    order = _get_order(
        db,
        order_id,
    )
    shipment = _get_order_shipment(
        db,
        order_id,
    )
    if shipment is None:
        return OrderTrackingResponse(
            order_id=order.id,
            order_status=order.status,
            shipment_available=False,
            shipment=None,
            message=(
                "Order has been cancelled."
                if order.status
                == OrderStatus.CANCELLED
                else "Shipment information is not yet available."
            ),
        )
    tracking_messages = {
        ShipmentStatus.PENDING:
            "Shipment is awaiting preparation.",
        ShipmentStatus.PACKED:
            "Order has been packed.",
        ShipmentStatus.SHIPPED:
            "Order has been dispatched.",
        ShipmentStatus.IN_TRANSIT:
            "Order is in transit.",
        ShipmentStatus.OUT_FOR_DELIVERY:
            "Order is out for delivery.",
        ShipmentStatus.DELIVERED:
            "Order has been delivered.",
        ShipmentStatus.DELIVERY_FAILED:
            "Delivery attempt was unsuccessful.",
        ShipmentStatus.RETURNED_TO_ORIGIN:
            "Shipment has been returned to origin.",
        ShipmentStatus.CANCELLED:
            "Shipment has been cancelled.",
    }
    return OrderTrackingResponse(
        order_id=order.id,
        order_status=order.status,
        shipment_available=True,
        shipment=BusinessShipmentResponse.model_validate(
            shipment
        ),
        message=tracking_messages.get(
            shipment.shipment_status,
            "Shipment status is unavailable.",
        ),
    )

def verify_order_payment(
    db: Session,
    order_id: UUID,
) -> PaymentVerificationResponse:
    order = _get_order(
        db,
        order_id,
    )
    payments = _get_order_payments(
        db,
        order_id,
    )
    refunds = _get_order_refunds(
        db,
        order_id,
    )
    paid_amount = _calculate_paid_amount(
        payments
    )
    refunded_amount = _calculate_refunded_amount(
        refunds
    )
    net_paid_amount = (
        paid_amount - refunded_amount
    )
    outstanding_amount = (
        ZERO_AMOUNT
        if order.status == OrderStatus.CANCELLED
        else max(
            order.total_amount - paid_amount,
            ZERO_AMOUNT,
        )
    )
    latest_payment = (
        payments[0]
        if payments
        else None
    )
    successful_payment = next(
        (
            payment
            for payment in payments
            if payment.payment_status
            == PaymentStatus.SUCCESS
        ),
        None,
    )
    payment_verified = (
        successful_payment is not None
        and paid_amount == order.total_amount
    )
    if (
        paid_amount > ZERO_AMOUNT
        and refunded_amount >= paid_amount
    ):
        message = "Payment has been fully refunded."
    elif refunded_amount > ZERO_AMOUNT:
        message = "Payment has been partially refunded."
    elif payment_verified:
        message = "Order payment has been verified."
    elif not payments:
        message = "No payment record found."
    elif (
        latest_payment.payment_status
        == PaymentStatus.PROCESSING
    ):
        message = "Payment is currently processing."
    elif (
        latest_payment.payment_status
        == PaymentStatus.FAILED
    ):
        message = "The latest payment attempt failed."
    elif (
        latest_payment.payment_status
        == PaymentStatus.CANCELLED
    ):
        message = "The latest payment attempt was cancelled."
    else:
        message = "Order payment has not been fully verified."
    return PaymentVerificationResponse(
        order_id=order.id,
        order_amount=order.total_amount,
        paid_amount=paid_amount,
        refunded_amount=refunded_amount,
        net_paid_amount=net_paid_amount,
        outstanding_amount=outstanding_amount,
        payment_verified=payment_verified,
        latest_payment_status=(
            latest_payment.payment_status
            if latest_payment is not None
            else None
        ),
        successful_payment=(
            BusinessPaymentResponse.model_validate(
                successful_payment
            )
            if successful_payment is not None
            else None
        ),
        message=message,
    )

def get_refund_tracking(
    db: Session,
    order_id: UUID,
) -> RefundTrackingResponse:
    order = _get_order(
        db,
        order_id,
    )
    return_request = _get_order_return(
        db,
        order_id,
    )
    refunds = _get_order_refunds(
        db,
        order_id,
    )
    latest_refund = (
        refunds[0]
        if refunds
        else None
    )
    total_refunded_amount = (
        _calculate_refunded_amount(refunds)
    )
    refund_messages = {
        RefundStatus.PENDING:
            "Refund is awaiting processing.",
        RefundStatus.PROCESSING:
            "Refund is currently processing.",
        RefundStatus.SUCCESS:
            "Refund has been processed successfully.",
        RefundStatus.FAILED:
            "Refund processing failed.",
        RefundStatus.CANCELLED:
            "Refund has been cancelled.",
    }
    if return_request is None:
        message = "No return request found for this order."
    elif latest_refund is None:
        message = "Refund has not been initiated."
    else:
        message = refund_messages.get(
            latest_refund.refund_status,
            "Refund status is unavailable.",
        )
    return RefundTrackingResponse(
        order_id=order.id,
        return_request_id=(
            return_request.id
            if return_request is not None
            else None
        ),
        return_status=(
            return_request.return_status
            if return_request is not None
            else None
        ),
        refund_available=bool(refunds),
        latest_refund=(
            BusinessRefundResponse.model_validate(
                latest_refund
            )
            if latest_refund is not None
            else None
        ),
        total_refunded_amount=total_refunded_amount,
        refunds=[
            BusinessRefundResponse.model_validate(
                refund
            )
            for refund in refunds
        ],
        message=message,
    )

def get_customer_order_history(
    db: Session,
    customer_id: UUID,
    page: int = 1,
    page_size: int = 20,
    order_status: OrderStatus | None = None,
) -> CustomerOrderHistoryResponse:
    customer = _get_customer(
        db,
        customer_id,
    )
    filters = [
        Order.customer_id == customer.id
    ]
    if order_status is not None:
        filters.append(
            Order.status == order_status
        )
    total = db.scalar(
        select(
            func.count(Order.id)
        ).where(*filters)
    ) or 0
    statement = (
        select(Order)
        .where(*filters)
        .order_by(
            Order.created_at.desc(),
            Order.id.desc(),
        )
        .offset(
            (page - 1) * page_size
        )
        .limit(page_size)
    )
    orders = db.scalars(
        statement
    ).all()
    return CustomerOrderHistoryResponse(
        customer_id=customer.id,
        orders=[
            BusinessOrderResponse.model_validate(
                order
            )
            for order in orders
        ],
        total=total,
        page=page,
        page_size=page_size,
    )

def check_cancellation_eligibility(
    db: Session,
    order_id: UUID,
) -> CancellationEligibilityResponse:
    order = _get_order(
        db,
        order_id,
    )
    shipment = _get_order_shipment(
        db,
        order_id,
    )
    payments = _get_order_payments(
        db,
        order_id,
    )
    refunds = _get_order_refunds(
        db,
        order_id,
    )
    paid_amount = _calculate_paid_amount(
        payments
    )
    refunded_amount = _calculate_refunded_amount(
        refunds
    )
    refundable_amount = max(
        paid_amount - refunded_amount,
        ZERO_AMOUNT,
    )
    shipment_status = (
        shipment.shipment_status
        if shipment is not None
        else None
    )
    def result(
        eligible: bool,
        reason_code: str,
        reason: str,
        refund_required: bool = False,
    ) -> CancellationEligibilityResponse:
        return CancellationEligibilityResponse(
            order_id=order.id,
            order_status=order.status,
            eligible=eligible,
            refund_required=refund_required,
            refund_amount=(
                refundable_amount
                if refund_required
                else ZERO_AMOUNT
            ),
            shipment_status=shipment_status,
            reason_code=reason_code,
            reason=reason,
        )
    if order.status == OrderStatus.CANCELLED:
        return result(
            False,
            "ORDER_ALREADY_CANCELLED",
            "Order has already been cancelled.",
        )
    if order.status == OrderStatus.DELIVERED:
        return result(
            False,
            "ORDER_ALREADY_DELIVERED",
            "Delivered orders cannot be cancelled. "
            "Check return eligibility instead.",
        )
    if order.status == OrderStatus.SHIPPED:
        return result(
            False,
            "ORDER_ALREADY_SHIPPED",
            "Dispatched orders cannot be cancelled.",
        )
    if shipment_status in {
        ShipmentStatus.SHIPPED,
        ShipmentStatus.IN_TRANSIT,
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.DELIVERED,
        ShipmentStatus.DELIVERY_FAILED,
        ShipmentStatus.RETURNED_TO_ORIGIN,
    }:
        return result(
            False,
            "SHIPMENT_ALREADY_DISPATCHED",
            "Shipment requires manual support intervention.",
      )
    if any(
        payment.payment_status
        == PaymentStatus.PROCESSING
        for payment in payments
    ):
        return result(
            False,
            "PAYMENT_PROCESSING",
            "Wait until payment processing is completed.",
        )
    if _get_order_return(db, order_id) is not None:
        return result(
            False,
            "RETURN_REQUEST_EXISTS",
            "An existing return request requires review.",
        )
    if refundable_amount > ZERO_AMOUNT:
        return result(
            False,
            "REFUND_WORKFLOW_REQUIRED",
            "Paid orders require manual cancellation "
            "and refund handling.",
            refund_required=True,
        )
    if shipment_status in {
        ShipmentStatus.PENDING,
        ShipmentStatus.PACKED,
    }:
        return result(
            False,
            "ACTIVE_SHIPMENT_EXISTS",
            "Shipment cancellation must be handled "
            "before cancelling the order.",
        )
    if any(
        payment.payment_status
        == PaymentStatus.PENDING
        for payment in payments
    ):
        return result(
            False,
            "PENDING_PAYMENT_EXISTS",
            "Pending payment must be cancelled first.",
        )
    if order.status.value not in {
        "PENDING",
        "CONFIRMED",
    }:
        return result(
            False,
            "ORDER_STATUS_NOT_ELIGIBLE",
            "Current order status requires manual review.",
        )
    return result(
        True,
        "CANCELLATION_ALLOWED",
        "Order is eligible for cancellation.",
    )

def get_return_eligibility(
    db: Session,
    order_id: UUID,
) -> ReturnEligibilityResponse:
    return check_return_eligibility(
        db=db,
        order_id=order_id,
    )