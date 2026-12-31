from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    Query,
    status,
)
from sqlalchemy.orm import Session

from commerce.database import get_db
from commerce.enums import PaymentMethod, PaymentStatus

from commerce.schemas.payment import (
    PaymentCancelRequest,
    PaymentCreate,
    PaymentListResponse,
    PaymentResponse,
    PaymentRetry,
    PaymentSimulationRequest,
    PaymentStatusHistoryResponse,
)

from commerce.services.payment import (
    cancel_payment,
    create_payment,
    get_order_payments,
    get_payment,
    get_payment_history,
    list_payments,
    process_payment,
    retry_payment,
    simulate_payment,
)
from common.routing import LoggingRoute
from commerce.dependencies.auth import (
    require_admin_write_access,
)


router = APIRouter(
    prefix="/api/v1/payments",
    tags=["Payments"],
    route_class=LoggingRoute,
    dependencies=[
        Depends(require_admin_write_access),
    ],
)


DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]


IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=128,
    ),
]


@router.post(
    "",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment_endpoint(
    payload: PaymentCreate,
    db: DatabaseSession,
    idempotency_key: IdempotencyKey,
):
    return create_payment(
        db=db,
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.get(
    "",
    response_model=PaymentListResponse,
)
def list_payments_endpoint(
    db: DatabaseSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,
    payment_status: PaymentStatus | None = None,
    payment_method: PaymentMethod | None = None,
    order_id: UUID | None = None,
):
    return list_payments(
        db=db,
        page=page,
        page_size=page_size,
        payment_status=payment_status,
        payment_method=payment_method,
        order_id=order_id,
    )


@router.get(
    "/order/{order_id}",
    response_model=list[PaymentResponse],
)
def get_order_payments_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):
    return get_order_payments(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
)
def get_payment_endpoint(
    payment_id: UUID,
    db: DatabaseSession,
):
    return get_payment(
        db=db,
        payment_id=payment_id,
    )


@router.post(
    "/{payment_id}/process",
    response_model=PaymentResponse,
)
def process_payment_endpoint(
    payment_id: UUID,
    db: DatabaseSession,
):
    return process_payment(
        db=db,
        payment_id=payment_id,
    )


@router.post(
    "/{payment_id}/simulate",
    response_model=PaymentResponse,
)
def simulate_payment_endpoint(
    payment_id: UUID,
    payload: PaymentSimulationRequest,
    db: DatabaseSession,
):
    return simulate_payment(
        db=db,
        payment_id=payment_id,
        payload=payload,
    )


@router.post(
    "/{payment_id}/retry",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
def retry_payment_endpoint(
    payment_id: UUID,
    payload: PaymentRetry,
    db: DatabaseSession,
    idempotency_key: IdempotencyKey,
):
    return retry_payment(
        db=db,
        payment_id=payment_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/{payment_id}/cancel",
    response_model=PaymentResponse,
)
def cancel_payment_endpoint(
    payment_id: UUID,
    payload: PaymentCancelRequest,
    db: DatabaseSession,
):
    return cancel_payment(
        db=db,
        payment_id=payment_id,
        reason=payload.reason,
    )


@router.get(
    "/{payment_id}/history",
    response_model=list[PaymentStatusHistoryResponse],
)
def get_payment_history_endpoint(
    payment_id: UUID,
    db: DatabaseSession,
):
    return get_payment_history(
        db=db,
        payment_id=payment_id,
    )