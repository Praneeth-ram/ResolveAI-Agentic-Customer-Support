
import hashlib
import json
import uuid

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from common.exceptions import ConflictError, NotFoundError
from common.logging import get_logger

from commerce.enums import OrderStatus, ProductStatus

from commerce.models.customer import Customer
from commerce.models.product import Product
from commerce.models.order import Order
from commerce.models.order_item import OrderItem
from commerce.models.order_status_history import (
    OrderStatusHistory,
)

from commerce.schemas.order import (
    MAX_ORDER_AMOUNT,
    OrderCreate,
    OrderCancel,
    OrderFilter,
    OrderListResponse,
    OrderSummaryResponse,
    OrderResponse,
    OrderItemResponse,
    OrderStatusHistoryResponse,
)

from commerce.services.inventory import (
    lock_inventory_by_product_id,
    reserve_stock_for_order,
    release_stock_for_order,
    deduct_stock_for_order,
)


logger = get_logger(__name__)


ALLOWED_ORDER_TRANSITIONS = {
    OrderStatus.PENDING: {
        OrderStatus.CONFIRMED,
        OrderStatus.CANCELLED,
    },

    OrderStatus.CONFIRMED: {
        OrderStatus.PROCESSING,
        OrderStatus.CANCELLED,
    },

    OrderStatus.PROCESSING: {
        OrderStatus.SHIPPED,
        OrderStatus.CANCELLED,
    },

    OrderStatus.SHIPPED: {
        OrderStatus.DELIVERED,
    },

    OrderStatus.DELIVERED: set(),

    OrderStatus.CANCELLED: set(),
}


# ==========================================
# GENERATE ORDER NUMBER
# ==========================================

def generate_order_number() -> str:

    return f"ORD-{uuid.uuid4().hex[:24].upper()}"


# ==========================================
# GENERATE REQUEST HASH
# ==========================================

def generate_request_hash(
    payload: OrderCreate,
) -> str:

    data = payload.model_dump(mode="json")

    data["items"] = sorted(
        data["items"],
        key=lambda item: item["product_id"],
    )

    serialized_data = json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        serialized_data.encode("utf-8")
    ).hexdigest()


# ==========================================
# CUSTOMER LOOKUP
# ==========================================

def _get_customer_or_raise(
    db: Session,
    customer_id: UUID,
    *,
    for_update: bool = False,
) -> Customer:

    statement = select(Customer).where(
        Customer.id == customer_id
    )

    if for_update:

        statement = (
            statement
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    customer = db.execute(
        statement
    ).scalar_one_or_none()

    if customer is None:

        raise NotFoundError(
            "Customer not found"
        )

    return customer


# ==========================================
# ORDER LOOKUP
# ==========================================

def _get_order_or_raise(
    db: Session,
    order_id: UUID,
    *,
    for_update: bool = False,
) -> Order:

    statement = (
        select(Order)
        .options(
            selectinload(Order.items)
        )
        .where(
            Order.id == order_id
        )
    )

    if for_update:

        statement = (
            statement
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    order = db.execute(
        statement
    ).scalar_one_or_none()

    if order is None:

        raise NotFoundError(
            "Order not found"
        )

    return order


# ==========================================
# IDEMPOTENCY LOOKUP
# ==========================================

def _get_order_by_idempotency_key(
    db: Session,
    idempotency_key: str,
) -> Order | None:

    statement = (
        select(Order)
        .options(
            selectinload(Order.items)
        )
        .where(
            Order.idempotency_key == idempotency_key
        )
    )

    return db.execute(
        statement
    ).scalar_one_or_none()


def _validate_existing_request(
    order: Order,
    request_hash: str,
) -> None:

    if order.request_hash != request_hash:

        raise ConflictError(
            "Idempotency key has already been used "
            "with a different order payload"
        )


# ==========================================
# LOCK PRODUCTS
# ==========================================

def _lock_products(
    db: Session,
    product_ids: list[UUID],
) -> dict[UUID, Product]:

    statement = (
        select(Product)
        .where(
            Product.id.in_(product_ids)
        )
        .order_by(Product.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    products = db.execute(
        statement
    ).scalars().all()

    product_mapping = {
        product.id: product
        for product in products
    }

    missing_products = (
        set(product_ids)
        - set(product_mapping)
    )

    if missing_products:

        raise NotFoundError(
            "One or more requested products "
            "do not exist"
        )

    return product_mapping


# ==========================================
# LOCK INVENTORY RECORDS
# ==========================================

def _lock_inventory_records(
    db: Session,
    product_ids: list[UUID],
) -> dict:

    inventory_mapping = {}

    for product_id in sorted(set(product_ids)):

        inventory_mapping[product_id] = (
            lock_inventory_by_product_id(
                db=db,
                product_id=product_id,
            )
        )

    return inventory_mapping


# ==========================================
# ADD ORDER STATUS HISTORY
# ==========================================

def _add_status_history(
    db: Session,
    order_id: UUID,
    previous_status: OrderStatus | None,
    new_status: OrderStatus,
    reason: str | None = None,
) -> None:

    last_sequence = db.execute(
        select(
            func.max(
                OrderStatusHistory.sequence_number
            )
        ).where(
            OrderStatusHistory.order_id == order_id
        )
    ).scalar_one()

    history = OrderStatusHistory(
        order_id=order_id,
        sequence_number=(last_sequence or 0) + 1,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
    )

    db.add(history)


# ==========================================
# CREATE ORDER
# ==========================================

def create_order(
    db: Session,
    payload: OrderCreate,
    idempotency_key: str,
) -> OrderResponse:

    request_hash = generate_request_hash(
        payload
    )

    try:

        # Check for repeated requests.

        existing_order = (
            _get_order_by_idempotency_key(
                db,
                idempotency_key,
            )
        )

        if existing_order is not None:

            _validate_existing_request(
                existing_order,
                request_hash,
            )

            response = OrderResponse.model_validate(
                existing_order
            )

            db.rollback()

            return response

        # Verify and lock customer.

        _get_customer_or_raise(
            db,
            payload.customer_id,
            for_update=True,
        )

        # Recheck after acquiring the customer lock.

        existing_order = (
            _get_order_by_idempotency_key(
                db,
                idempotency_key,
            )
        )

        if existing_order is not None:

            _validate_existing_request(
                existing_order,
                request_hash,
            )

            response = OrderResponse.model_validate(
                existing_order
            )

            db.rollback()

            return response

        product_ids = [
            item.product_id
            for item in payload.items
        ]

        # Lock all products in deterministic order.

        products = _lock_products(
            db,
            product_ids,
        )

        # Verify product availability.

        for product in products.values():

            if product.status != ProductStatus.ACTIVE:

                raise ConflictError(
                    f"Product {product.product_code} "
                    "is not active"
                )

            if product.currency != "INR":

                raise ConflictError(
                    "Unsupported product currency"
                )

        # Lock inventory after locking products.

        inventories = _lock_inventory_records(
            db,
            product_ids,
        )

        order_items = []

        subtotal = Decimal("0.00")

        # Reserve stock and capture price snapshots.

        for requested_item in payload.items:

            product = products[
                requested_item.product_id
            ]

            inventory = inventories[
                requested_item.product_id
            ]

            quantity = requested_item.quantity

            reserve_stock_for_order(
                inventory=inventory,
                quantity=quantity,
            )

            unit_price = product.price

            total_price = (
                unit_price * quantity
            )

            if total_price > MAX_ORDER_AMOUNT:

                raise ConflictError(
                    "Order item total exceeds "
                    "supported monetary limit"
                )

            subtotal += total_price

            order_item = OrderItem(
                product_id=product.id,
                product_code=product.product_code,
                product_name=product.name,
                quantity=quantity,
                unit_price=unit_price,
                total_price=total_price,
            )

            order_items.append(
                order_item
            )

        if subtotal > MAX_ORDER_AMOUNT:

            raise ConflictError(
                "Order subtotal exceeds "
                "supported monetary limit"
            )

        discount_amount = Decimal("0.00")

        shipping_charge = Decimal("0.00")

        tax_amount = Decimal("0.00")

        total_amount = (
            subtotal
            - discount_amount
            + shipping_charge
            + tax_amount
        )

        if total_amount > MAX_ORDER_AMOUNT:

            raise ConflictError(
                "Order total exceeds "
                "supported monetary limit"
            )

        order = Order(
            order_number=generate_order_number(),
            customer_id=payload.customer_id,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            status=OrderStatus.PENDING,
            subtotal=subtotal,
            discount_amount=discount_amount,
            shipping_charge=shipping_charge,
            tax_amount=tax_amount,
            total_amount=total_amount,
            currency="INR",
            shipping_address=(
                payload.shipping_address.model_dump(
                    mode="json"
                )
            ),
            items=order_items,
        )

        db.add(order)

        # Flush generates order and item UUIDs.

        db.flush()

        _add_status_history(
            db=db,
            order_id=order.id,
            previous_status=None,
            new_status=OrderStatus.PENDING,
            reason="Order created",
        )

        db.flush()

        response = OrderResponse.model_validate(
            order
        )

        # Commit order, items, history and inventory
        # changes as one atomic transaction.

        db.commit()

        logger.info(
            "Order created successfully"
        )

        return response

    except IntegrityError as exc:

        db.rollback()

        # Handle concurrent requests using
        # the same idempotency key.

        try:

            existing_order = (
                _get_order_by_idempotency_key(
                    db,
                    idempotency_key,
                )
            )

            if existing_order is not None:

                _validate_existing_request(
                    existing_order,
                    request_hash,
                )

                response = OrderResponse.model_validate(
                    existing_order
                )

                db.rollback()

                return response

        except Exception:

            db.rollback()

            raise

        db.rollback()

        sqlstate = (
            getattr(exc.orig, "sqlstate", None)
            or getattr(exc.orig, "pgcode", None)
        )

        if sqlstate == "23505":

            raise ConflictError(
                "Order identifier conflict. "
                "Retry using the same idempotency key."
            ) from exc

        raise

    except Exception:

        db.rollback()

        raise


# ==========================================
# GET ORDER BY UUID
# ==========================================

def get_order_by_id(
    db: Session,
    order_id: UUID,
) -> OrderResponse:

    order = _get_order_or_raise(
        db,
        order_id,
    )

    return OrderResponse.model_validate(
        order
    )


# ==========================================
# GET ORDER BY NUMBER
# ==========================================

def get_order_by_number(
    db: Session,
    order_number: str,
) -> OrderResponse:

    normalized_number = (
        order_number.strip().upper()
    )

    statement = (
        select(Order)
        .options(
            selectinload(Order.items)
        )
        .where(
            Order.order_number == normalized_number
        )
    )

    order = db.execute(
        statement
    ).scalar_one_or_none()

    if order is None:

        raise NotFoundError(
            "Order not found"
        )

    return OrderResponse.model_validate(
        order
    )


# ==========================================
# LIST AND FILTER ORDERS
# ==========================================

def list_orders(
    db: Session,
    filters: OrderFilter,
) -> OrderListResponse:

    conditions = []

    if filters.customer_id is not None:

        conditions.append(
            Order.customer_id == filters.customer_id
        )

    if filters.order_number is not None:

        conditions.append(
            Order.order_number == filters.order_number
        )

    if filters.status is not None:

        conditions.append(
            Order.status == filters.status
        )

    if filters.min_amount is not None:

        conditions.append(
            Order.total_amount >= filters.min_amount
        )

    if filters.max_amount is not None:

        conditions.append(
            Order.total_amount <= filters.max_amount
        )

    if filters.start_date is not None:

        conditions.append(
            Order.created_at >= filters.start_date
        )

    if filters.end_date is not None:

        conditions.append(
            Order.created_at <= filters.end_date
        )

    count_statement = (
        select(func.count(Order.id))
        .where(*conditions)
    )

    total = db.execute(
        count_statement
    ).scalar_one()

    statement = (
        select(Order)
        .options(
            selectinload(Order.items)
        )
        .where(*conditions)
        .order_by(
            Order.created_at.desc(),
            Order.id.asc(),
        )
        .offset(filters.offset)
        .limit(filters.limit)
    )

    orders = db.execute(
        statement
    ).scalars().all()

    return OrderListResponse(
        items=[
            OrderSummaryResponse.model_validate(
                order
            )
            for order in orders
        ],
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


# ==========================================
# GET CUSTOMER ORDERS
# ==========================================

def get_customer_orders(
    db: Session,
    customer_id: UUID,
    limit: int = 10,
    offset: int = 0,
) -> OrderListResponse:

    _get_customer_or_raise(
        db,
        customer_id,
    )

    filters = OrderFilter(
        customer_id=customer_id,
        limit=limit,
        offset=offset,
    )

    return list_orders(
        db,
        filters,
    )


# ==========================================
# GET ORDER ITEMS
# ==========================================

def get_order_items(
    db: Session,
    order_id: UUID,
) -> list[OrderItemResponse]:

    order = _get_order_or_raise(
        db,
        order_id,
    )

    return [
        OrderItemResponse.model_validate(item)
        for item in order.items
    ]


# ==========================================
# GET ORDER STATUS HISTORY
# ==========================================

def get_order_history(
    db: Session,
    order_id: UUID,
) -> list[OrderStatusHistoryResponse]:

    _get_order_or_raise(
        db,
        order_id,
    )

    statement = (
        select(OrderStatusHistory)
        .where(
            OrderStatusHistory.order_id == order_id
        )
        .order_by(
            OrderStatusHistory.sequence_number.asc()
        )
    )

    history = db.execute(
        statement
    ).scalars().all()

    return [
        OrderStatusHistoryResponse.model_validate(
            record
        )
        for record in history
    ]


# ==========================================
# UPDATE ORDER STATUS
# ==========================================

def _transition_order(
    db: Session,
    order_id: UUID,
    new_status: OrderStatus,
    reason: str | None = None,
) -> OrderResponse:

    try:

        # Lock the order to prevent simultaneous
        # shipment or cancellation.

        order = _get_order_or_raise(
            db,
            order_id,
            for_update=True,
        )

        previous_status = order.status

        # Same-state requests do not repeat
        # stock changes or history records.

        if previous_status == new_status:

            if (
                new_status == OrderStatus.CANCELLED
                and order.cancellation_reason != reason
            ):

                raise ConflictError(
                    "Order has already been cancelled "
                    "with a different reason"
                )

            response = OrderResponse.model_validate(
                order
            )

            db.rollback()

            return response

        allowed_statuses = (
            ALLOWED_ORDER_TRANSITIONS[
                previous_status
            ]
        )

        if new_status not in allowed_statuses:

            raise ConflictError(
                f"Cannot change order status from "
                f"{previous_status.value} to "
                f"{new_status.value}"
            )

        # Inventory changes are required only
        # during shipment and cancellation.

        if new_status in {
            OrderStatus.SHIPPED,
            OrderStatus.CANCELLED,
        }:

            product_ids = [
                item.product_id
                for item in order.items
            ]

            inventories = _lock_inventory_records(
                db,
                product_ids,
            )

            for item in order.items:

                inventory = inventories[
                    item.product_id
                ]

                if new_status == OrderStatus.SHIPPED:

                    deduct_stock_for_order(
                        inventory=inventory,
                        quantity=item.quantity,
                    )

                elif new_status == OrderStatus.CANCELLED:

                    release_stock_for_order(
                        inventory=inventory,
                        quantity=item.quantity,
                    )

        if new_status == OrderStatus.CANCELLED:

            if not reason:

                raise ConflictError(
                    "Cancellation reason is required"
                )

            order.cancellation_reason = reason

            order.cancelled_at = datetime.now(
                timezone.utc
            )

        order.status = new_status

        _add_status_history(
            db=db,
            order_id=order.id,
            previous_status=previous_status,
            new_status=new_status,
            reason=reason,
        )

        db.flush()

        # Refresh timestamps generated by
        # the existing TimestampMixin.

        db.refresh(
            order,
            attribute_names=["updated_at"],
        )

        response = OrderResponse.model_validate(
            order
        )

        db.commit()

        logger.info(
            "Order status updated successfully"
        )

        return response

    except Exception:

        db.rollback()

        raise


# ==========================================
# CONFIRM ORDER
# ==========================================

def confirm_order(
    db: Session,
    order_id: UUID,
) -> OrderResponse:

    return _transition_order(
        db=db,
        order_id=order_id,
        new_status=OrderStatus.CONFIRMED,
        reason="Order confirmed",
    )


# ==========================================
# PROCESS ORDER
# ==========================================

def process_order(
    db: Session,
    order_id: UUID,
) -> OrderResponse:

    return _transition_order(
        db=db,
        order_id=order_id,
        new_status=OrderStatus.PROCESSING,
        reason="Order processing started",
    )


# ==========================================
# SHIP ORDER
# ==========================================

def ship_order(
    db: Session,
    order_id: UUID,
) -> OrderResponse:

    return _transition_order(
        db=db,
        order_id=order_id,
        new_status=OrderStatus.SHIPPED,
        reason="Order shipped",
    )


# ==========================================
# DELIVER ORDER
# ==========================================

def deliver_order(
    db: Session,
    order_id: UUID,
) -> OrderResponse:

    return _transition_order(
        db=db,
        order_id=order_id,
        new_status=OrderStatus.DELIVERED,
        reason="Order delivered",
    )


# ==========================================
# CANCEL ORDER
# ==========================================

def cancel_order(
    db: Session,
    order_id: UUID,
    payload: OrderCancel,
) -> OrderResponse:

    return _transition_order(
        db=db,
        order_id=order_id,
        new_status=OrderStatus.CANCELLED,
        reason=payload.reason,
    )
