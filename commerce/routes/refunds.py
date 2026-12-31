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
from commerce.enums import RefundStatus

from commerce.schemas.refund import (
    RefundCancelRequest,
    RefundCreate,
    RefundListResponse,
    RefundResponse,
    RefundSimulationRequest,
)

from commerce.services.refund import (
    cancel_refund,
    create_refund,
    get_refund,
    get_refunds_by_order,
    get_refunds_by_return,
    list_refunds,
    process_refund,
    retry_refund,
    simulate_refund,
)
from common.routing import LoggingRoute
from commerce.dependencies.auth import (
    require_admin,
    require_support_write_access,
)

router = APIRouter(
    prefix="/api/v1/refunds",
    tags=["Refunds"],
    route_class=LoggingRoute,
    dependencies=[
        Depends(require_support_write_access),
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
    response_model=RefundResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_refund_endpoint(
    payload: RefundCreate,
    db: DatabaseSession,
    idempotency_key: IdempotencyKey,
):

    return create_refund(
        db=db,
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.get(
    "",
    response_model=RefundListResponse,
)
def list_refunds_endpoint(
    db: DatabaseSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,
    refund_status: RefundStatus | None = None,
    payment_id: UUID | None = None,
):

    return list_refunds(
        db=db,
        page=page,
        page_size=page_size,
        refund_status=refund_status,
        payment_id=payment_id,
    )


@router.get(
    "/return/{return_id}",
    response_model=list[RefundResponse],
)
def get_refunds_by_return_endpoint(
    return_id: UUID,
    db: DatabaseSession,
):

    return get_refunds_by_return(
        db=db,
        return_id=return_id,
    )


@router.get(
    "/order/{order_id}",
    response_model=list[RefundResponse],
)
def get_refunds_by_order_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_refunds_by_order(
        db=db,
        order_id=order_id,
    )


@router.get(
    "/{refund_id}",
    response_model=RefundResponse,
)
def get_refund_endpoint(
    refund_id: UUID,
    db: DatabaseSession,
):

    return get_refund(
        db=db,
        refund_id=refund_id,
    )


@router.post(
    "/{refund_id}/process",
    response_model=RefundResponse,
)
def process_refund_endpoint(
    refund_id: UUID,
    db: DatabaseSession,
):

    return process_refund(
        db=db,
        refund_id=refund_id,
    )


@router.post(
    "/{refund_id}/simulate",
    response_model=RefundResponse,
)
def simulate_refund_endpoint(
    refund_id: UUID,
    payload: RefundSimulationRequest,
    db: DatabaseSession,
):

    return simulate_refund(
        db=db,
        refund_id=refund_id,
        payload=payload,
    )


@router.post(
    "/{refund_id}/retry",
    response_model=RefundResponse,
    status_code=status.HTTP_201_CREATED,
)
def retry_refund_endpoint(
    refund_id: UUID,
    db: DatabaseSession,
    idempotency_key: IdempotencyKey,
):

    return retry_refund(
        db=db,
        refund_id=refund_id,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/{refund_id}/cancel",
    response_model=RefundResponse,
)
def cancel_refund_endpoint(
    refund_id: UUID,
    payload: RefundCancelRequest,
    db: DatabaseSession,
):

    return cancel_refund(
        db=db,
        refund_id=refund_id,
        reason=payload.reason,
    )