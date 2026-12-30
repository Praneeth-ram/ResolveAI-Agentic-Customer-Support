import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from commerce.enums import (
    CourierProvider,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    ShipmentStatus,
)

from commerce.models.order import Order
from commerce.models.payment import Payment
from commerce.models.shipment import Shipment
from commerce.models.shipment_status_history import (
    ShipmentStatusHistory,
)

from commerce.schemas.shipment import (
    ShipmentCreate,
    ShipmentDeliveryEstimateUpdate,
    ShipmentListResponse,
    ShipmentLocationUpdate,
    ShipmentResponse,
    ShipmentStatusHistoryResponse,
    ShipmentStatusUpdate,
    ShipmentTrackingResponse,
)


ALLOWED_SHIPMENT_TRANSITIONS = {
    ShipmentStatus.PENDING: {
        ShipmentStatus.PACKED,
        ShipmentStatus.CANCELLED,
    },

    ShipmentStatus.PACKED: {
        ShipmentStatus.SHIPPED,
        ShipmentStatus.CANCELLED,
    },

    ShipmentStatus.SHIPPED: {
        ShipmentStatus.IN_TRANSIT,
        ShipmentStatus.RETURNED_TO_ORIGIN,
    },

    ShipmentStatus.IN_TRANSIT: {
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.RETURNED_TO_ORIGIN,
    },

    ShipmentStatus.OUT_FOR_DELIVERY: {
        ShipmentStatus.DELIVERED,
        ShipmentStatus.DELIVERY_FAILED,
    },

    ShipmentStatus.DELIVERY_FAILED: {
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.RETURNED_TO_ORIGIN,
    },

    ShipmentStatus.DELIVERED: set(),

    ShipmentStatus.RETURNED_TO_ORIGIN: set(),

    ShipmentStatus.CANCELLED: set(),
}


TERMINAL_SHIPMENT_STATUSES = {
    ShipmentStatus.DELIVERED,
    ShipmentStatus.RETURNED_TO_ORIGIN,
    ShipmentStatus.CANCELLED,
}


COURIER_PREFIXES = {
    CourierProvider.DELHIVERY: "DLV",
    CourierProvider.BLUEDART: "BDT",
    CourierProvider.DTDC: "DTD",
    CourierProvider.EKART: "EKT",
    CourierProvider.INDIA_POST: "INP",
    CourierProvider.NOVACART_EXPRESS: "NCE",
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


def _bad_request(message: str):

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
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


def _get_shipment(
    db: Session,
    shipment_id: UUID,
    lock: bool = False,
) -> Shipment:

    statement = select(Shipment).where(
        Shipment.id == shipment_id
    )

    if lock:
        statement = statement.with_for_update()

    shipment = db.scalar(statement)

    if shipment is None:
        _not_found("Shipment not found.")

    return shipment


def _lock_shipment_and_order(
    db: Session,
    shipment_id: UUID,
) -> tuple[Shipment, Order]:

    order_id = db.scalar(
        select(Shipment.order_id).where(
            Shipment.id == shipment_id
        )
    )

    if order_id is None:
        _not_found("Shipment not found.")

    order = _get_order(
        db,
        order_id,
        lock=True,
    )

    shipment = _get_shipment(
        db,
        shipment_id,
        lock=True,
    )

    return shipment, order


def _generate_tracking_number(
    courier_provider: CourierProvider,
) -> str:

    prefix = COURIER_PREFIXES[courier_provider]

    date_part = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d")

    unique_part = uuid.uuid4().hex[:16].upper()

    return f"{prefix}-{date_part}-{unique_part}"


def _validate_order_payment(
    db: Session,
    order: Order,
) -> None:

    successful_payment = db.scalar(
        select(Payment.id).where(
            Payment.order_id == order.id,
            Payment.payment_status == PaymentStatus.SUCCESS,
            Payment.amount == order.total_amount,
        )
    )

    if successful_payment is not None:
        return

    cod_payment = db.scalar(
        select(Payment.id).where(
            Payment.order_id == order.id,
            Payment.payment_method
            == PaymentMethod.CASH_ON_DELIVERY,
            Payment.payment_status == PaymentStatus.PENDING,
            Payment.amount == order.total_amount,
        )
    )

    if cod_payment is not None:
        return

    _conflict(
        "Order must have a successful payment "
        "or an active cash-on-delivery payment."
    )


def _add_status_history(
    db: Session,
    shipment: Shipment,
    previous_status: ShipmentStatus | None,
    new_status: ShipmentStatus,
    location: str | None = None,
    remarks: str | None = None,
) -> None:

    last_event = db.scalar(
        select(
            func.max(
                ShipmentStatusHistory.event_number
            )
        ).where(
            ShipmentStatusHistory.shipment_id
            == shipment.id
        )
    )

    history = ShipmentStatusHistory(
        shipment_id=shipment.id,
        event_number=(last_event or 0) + 1,
        previous_status=previous_status,
        new_status=new_status,
        location=location,
        remarks=remarks,
    )

    db.add(history)


def _commit_shipment(
    db: Session,
    shipment: Shipment,
) -> ShipmentResponse:

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        _conflict(
            "Shipment operation conflicts with "
            "an existing record."
        )

    db.refresh(shipment)

    return ShipmentResponse.model_validate(shipment)


def _validate_active_shipment(
    shipment: Shipment,
) -> None:

    if (
        shipment.shipment_status
        in TERMINAL_SHIPMENT_STATUSES
    ):
        _conflict(
            "Terminal shipments cannot be modified."
        )


def _synchronize_order_status(
    order: Order,
    shipment_status: ShipmentStatus,
) -> None:

    if shipment_status == ShipmentStatus.SHIPPED:

        if order.order_status != OrderStatus.CONFIRMED:
            _conflict(
                "Only confirmed orders can be shipped."
            )

        order.order_status = OrderStatus.SHIPPED

    elif shipment_status == ShipmentStatus.DELIVERED:

        if order.order_status != OrderStatus.SHIPPED:
            _conflict(
                "Only shipped orders can be delivered."
            )

        order.order_status = OrderStatus.DELIVERED


def create_shipment(
    db: Session,
    payload: ShipmentCreate,
) -> ShipmentResponse:

    order = _get_order(
        db,
        payload.order_id,
        lock=True,
    )

    if order.order_status != OrderStatus.CONFIRMED:
        _conflict(
            "Shipment can only be created "
            "for a confirmed order."
        )

    existing_shipment = db.scalar(
        select(Shipment).where(
            Shipment.order_id == order.id
        )
    )

    if existing_shipment is not None:
        _conflict(
            "A shipment already exists for this order."
        )

    _validate_order_payment(
        db,
        order,
    )

    today = datetime.now(timezone.utc).date()

    if payload.estimated_delivery_date < today:
        _bad_request(
            "Estimated delivery date cannot be in the past."
        )

    shipment = Shipment(
        id=uuid.uuid4(),
        order_id=order.id,
        tracking_number=_generate_tracking_number(
            payload.courier_provider
        ),
        courier_provider=payload.courier_provider,
        shipment_status=ShipmentStatus.PENDING,
        estimated_delivery_date=(
            payload.estimated_delivery_date
        ),
        current_location=payload.current_location,
    )

    db.add(shipment)

    try:

        db.flush()

        _add_status_history(
            db=db,
            shipment=shipment,
            previous_status=None,
            new_status=ShipmentStatus.PENDING,
            location=shipment.current_location,
            remarks="Shipment created.",
        )

        return _commit_shipment(
            db,
            shipment,
        )

    except IntegrityError:

        db.rollback()

        _conflict(
            "Shipment could not be created because "
            "a conflicting record already exists."
        )


def get_shipment(
    db: Session,
    shipment_id: UUID,
) -> ShipmentResponse:

    shipment = _get_shipment(
        db,
        shipment_id,
    )

    return ShipmentResponse.model_validate(
        shipment
    )


def get_shipment_by_order(
    db: Session,
    order_id: UUID,
) -> ShipmentResponse:

    _get_order(
        db,
        order_id,
    )

    shipment = db.scalar(
        select(Shipment).where(
            Shipment.order_id == order_id
        )
    )

    if shipment is None:
        _not_found(
            "No shipment found for this order."
        )

    return ShipmentResponse.model_validate(
        shipment
    )


def list_shipments(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    shipment_status: ShipmentStatus | None = None,
    courier_provider: CourierProvider | None = None,
    order_id: UUID | None = None,
) -> ShipmentListResponse:

    filters = []

    if shipment_status is not None:

        filters.append(
            Shipment.shipment_status == shipment_status
        )

    if courier_provider is not None:

        filters.append(
            Shipment.courier_provider == courier_provider
        )

    if order_id is not None:

        filters.append(
            Shipment.order_id == order_id
        )

    total = db.scalar(
        select(
            func.count(Shipment.id)
        ).where(*filters)
    ) or 0

    statement = (
        select(Shipment)
        .where(*filters)
        .order_by(
            Shipment.created_at.desc(),
            Shipment.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    shipments = db.scalars(statement).all()

    return ShipmentListResponse(
        items=[
            ShipmentResponse.model_validate(shipment)
            for shipment in shipments
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def update_shipment_status(
    db: Session,
    shipment_id: UUID,
    payload: ShipmentStatusUpdate,
) -> ShipmentResponse:

    shipment, order = _lock_shipment_and_order(
        db,
        shipment_id,
    )

    previous_status = shipment.shipment_status

    new_status = payload.shipment_status

    if previous_status == new_status:

        return ShipmentResponse.model_validate(
            shipment
        )

    allowed_statuses = ALLOWED_SHIPMENT_TRANSITIONS[
        previous_status
    ]

    if new_status not in allowed_statuses:

        _conflict(
            f"Cannot transition shipment from "
            f"{previous_status.value} "
            f"to {new_status.value}."
        )

    if (
        order.order_status == OrderStatus.CANCELLED
        and new_status != ShipmentStatus.CANCELLED
    ):
        _conflict(
            "Cannot update shipment for a cancelled order."
        )

    if new_status == ShipmentStatus.SHIPPED:

        _validate_order_payment(
            db,
            order,
        )

    _synchronize_order_status(
        order,
        new_status,
    )

    shipment.shipment_status = new_status

    if payload.location is not None:

        shipment.current_location = payload.location

    if new_status == ShipmentStatus.SHIPPED:

        shipment.shipped_at = datetime.now(
            timezone.utc
        )

    elif new_status == ShipmentStatus.DELIVERED:

        shipment.delivered_at = datetime.now(
            timezone.utc
        )

        shipment.delivery_failure_reason = None

    elif new_status == ShipmentStatus.DELIVERY_FAILED:

        shipment.delivery_failure_reason = payload.remarks

    elif new_status == ShipmentStatus.OUT_FOR_DELIVERY:

        shipment.delivery_failure_reason = None

    elif new_status == ShipmentStatus.RETURNED_TO_ORIGIN:

        shipment.delivery_failure_reason = payload.remarks

    _add_status_history(
        db=db,
        shipment=shipment,
        previous_status=previous_status,
        new_status=new_status,
        location=shipment.current_location,
        remarks=(
            payload.remarks
            or f"Shipment status updated to {new_status.value}."
        ),
    )

    return _commit_shipment(
        db,
        shipment,
    )


def update_shipment_location(
    db: Session,
    shipment_id: UUID,
    payload: ShipmentLocationUpdate,
) -> ShipmentResponse:

    shipment, order = _lock_shipment_and_order(
        db,
        shipment_id,
    )

    _validate_active_shipment(shipment)

    if order.order_status == OrderStatus.CANCELLED:
        _conflict(
            "Cannot update shipment for a cancelled order."
        )

    shipment.current_location = payload.location

    _add_status_history(
        db=db,
        shipment=shipment,
        previous_status=shipment.shipment_status,
        new_status=shipment.shipment_status,
        location=payload.location,
        remarks=(
            payload.remarks
            or "Shipment location updated."
        ),
    )

    return _commit_shipment(
        db,
        shipment,
    )


def update_delivery_estimate(
    db: Session,
    shipment_id: UUID,
    payload: ShipmentDeliveryEstimateUpdate,
) -> ShipmentResponse:

    shipment, order = _lock_shipment_and_order(
        db,
        shipment_id,
    )

    _validate_active_shipment(shipment)

    if order.order_status == OrderStatus.CANCELLED:
        _conflict(
            "Cannot update shipment for a cancelled order."
        )

    today = datetime.now(timezone.utc).date()

    if payload.estimated_delivery_date < today:

        _bad_request(
            "Estimated delivery date cannot be in the past."
        )

    previous_date = shipment.estimated_delivery_date

    shipment.estimated_delivery_date = (
        payload.estimated_delivery_date
    )

    _add_status_history(
        db=db,
        shipment=shipment,
        previous_status=shipment.shipment_status,
        new_status=shipment.shipment_status,
        location=shipment.current_location,
        remarks=(
            f"Estimated delivery date changed from "
            f"{previous_date} to "
            f"{payload.estimated_delivery_date}. "
            f"Reason: {payload.remarks}"
        ),
    )

    return _commit_shipment(
        db,
        shipment,
    )


def get_shipment_history(
    db: Session,
    shipment_id: UUID,
) -> list[ShipmentStatusHistoryResponse]:

    _get_shipment(
        db,
        shipment_id,
    )

    statement = (
        select(ShipmentStatusHistory)
        .where(
            ShipmentStatusHistory.shipment_id
            == shipment_id
        )
        .order_by(
            ShipmentStatusHistory.event_number.asc()
        )
    )

    histories = db.scalars(statement).all()

    return [
        ShipmentStatusHistoryResponse.model_validate(
            history
        )
        for history in histories
    ]


def track_shipment(
    db: Session,
    tracking_number: str,
) -> ShipmentTrackingResponse:

    normalized_tracking_number = (
        tracking_number.strip().upper()
    )

    shipment = db.scalar(
        select(Shipment).where(
            Shipment.tracking_number
            == normalized_tracking_number
        )
    )

    if shipment is None:

        _not_found(
            "Shipment tracking number not found."
        )

    history = get_shipment_history(
        db,
        shipment.id,
    )

    return ShipmentTrackingResponse(
        shipment=ShipmentResponse.model_validate(
            shipment
        ),
        history=history,
    )