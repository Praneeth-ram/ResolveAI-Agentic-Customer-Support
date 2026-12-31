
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
from commerce.dependencies.auth import (
    require_admin_write_access,
)
from common.routing import LoggingRoute

from commerce.database import get_db

from commerce.schemas.order import (
    OrderNumber,
    OrderCreate,
    OrderCancel,
    OrderResponse,
    OrderItemResponse,
    OrderStatusHistoryResponse,
    OrderFilter,
    OrderListResponse,
)

from commerce.services.order import (
    create_order,
    get_order_by_id,
    get_order_by_number,
    list_orders,
    get_customer_orders,
    get_order_items,
    get_order_history,
    confirm_order,
    process_order,
    ship_order,
    deliver_order,
    cancel_order,
)


router = APIRouter(
    prefix="/api/v1/orders",
    tags=["Orders"],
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
        max_length=100,
        pattern=r"^[A-Za-z0-9_-]+$",
        description=(
            "Unique request identifier. "
            "Reuse the same key when retrying "
            "the same order creation request."
        ),
    ),
]


# ==========================================
# CREATE ORDER
# ==========================================

@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new order",
)
def create_order_endpoint(
    payload: OrderCreate,
    db: DatabaseSession,
    idempotency_key: IdempotencyKey,
):

    return create_order(
        db=db,
        payload=payload,
        idempotency_key=idempotency_key,
    )


# ==========================================
# LIST ORDERS
# ==========================================

@router.get(
    "",
    response_model=OrderListResponse,
    status_code=status.HTTP_200_OK,
    summary="List and filter orders",
)
def list_orders_endpoint(
    db: DatabaseSession,
    filters: Annotated[OrderFilter, Query()],
):

    return list_orders(
        db=db,
        filters=filters,
    )


# ==========================================
# GET ORDER BY NUMBER
# ==========================================

@router.get(
    "/number/{order_number}",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve order by order number",
)
def get_order_by_number_endpoint(
    order_number: OrderNumber,
    db: DatabaseSession,
):

    return get_order_by_number(
        db=db,
        order_number=order_number,
    )


# ==========================================
# GET CUSTOMER ORDERS
# ==========================================

@router.get(
    "/customer/{customer_id}",
    response_model=OrderListResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve customer orders",
)
def get_customer_orders_endpoint(
    customer_id: UUID,
    db: DatabaseSession,
    limit: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 10,
    offset: Annotated[
        int,
        Query(ge=0),
    ] = 0,
):

    return get_customer_orders(
        db=db,
        customer_id=customer_id,
        limit=limit,
        offset=offset,
    )


# ==========================================
# GET ORDER BY UUID
# ==========================================

@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve order details",
)
def get_order_by_id_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_order_by_id(
        db=db,
        order_id=order_id,
    )


# ==========================================
# GET ORDER ITEMS
# ==========================================

@router.get(
    "/{order_id}/items",
    response_model=list[OrderItemResponse],
    status_code=status.HTTP_200_OK,
    summary="Retrieve order items",
)
def get_order_items_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_order_items(
        db=db,
        order_id=order_id,
    )


# ==========================================
# GET ORDER HISTORY
# ==========================================

@router.get(
    "/{order_id}/history",
    response_model=list[OrderStatusHistoryResponse],
    status_code=status.HTTP_200_OK,
    summary="Retrieve order status history",
)
def get_order_history_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return get_order_history(
        db=db,
        order_id=order_id,
    )


# ==========================================
# CONFIRM ORDER
# ==========================================

@router.post(
    "/{order_id}/confirm",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Confirm an order",
)
def confirm_order_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return confirm_order(
        db=db,
        order_id=order_id,
    )


# ==========================================
# PROCESS ORDER
# ==========================================

@router.post(
    "/{order_id}/process",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Start order processing",
)
def process_order_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return process_order(
        db=db,
        order_id=order_id,
    )


# ==========================================
# SHIP ORDER
# ==========================================

@router.post(
    "/{order_id}/ship",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Ship an order",
)
def ship_order_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return ship_order(
        db=db,
        order_id=order_id,
    )


# ==========================================
# DELIVER ORDER
# ==========================================

@router.post(
    "/{order_id}/deliver",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark order as delivered",
)
def deliver_order_endpoint(
    order_id: UUID,
    db: DatabaseSession,
):

    return deliver_order(
        db=db,
        order_id=order_id,
    )


# ==========================================
# CANCEL ORDER
# ==========================================

@router.post(
    "/{order_id}/cancel",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel an order",
)
def cancel_order_endpoint(
    order_id: UUID,
    payload: OrderCancel,
    db: DatabaseSession,
):

    return cancel_order(
        db=db,
        order_id=order_id,
        payload=payload,
    )
