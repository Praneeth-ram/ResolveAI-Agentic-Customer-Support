
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from common.exceptions import ConflictError, NotFoundError
from common.logging import get_logger

from commerce.enums import InventoryStatus, ProductStatus
from commerce.models.inventory import Inventory
from commerce.models.product import Product

from commerce.schemas.inventory import (
    MAX_INVENTORY_QUANTITY,
    InventoryCreate,
    InventoryUpdate,
    InventoryRestock,
    InventoryAdjustment,
    InventoryReserve,
    InventoryRelease,
    InventoryDeduct,
    InventoryResponse,
    InventoryFilter,
    InventoryListResponse,
)


logger = get_logger(__name__)


# ==========================================
# INTERNAL HELPER FUNCTIONS
# ==========================================

def _get_inventory_or_raise(
    db: Session,
    inventory_id: UUID,
    *,
    for_update: bool = False,
) -> Inventory:

    statement = select(Inventory).where(
        Inventory.id == inventory_id
    )

    if for_update:
        statement = statement.with_for_update()

    inventory = db.execute(
        statement
    ).scalar_one_or_none()

    if inventory is None:
        raise NotFoundError(
            "Inventory record not found"
        )

    return inventory


def _get_product_or_raise(
    db: Session,
    product_id: UUID,
    *,
    for_update: bool = False,
) -> Product:

    statement = select(Product).where(
        Product.id == product_id
    )

    if for_update:
        statement = statement.with_for_update()

    product = db.execute(
        statement
    ).scalar_one_or_none()

    if product is None:
        raise NotFoundError(
            "Product not found"
        )

    return product


def _commit_and_refresh(
    db: Session,
    inventory: Inventory,
) -> Inventory:

    try:

        db.commit()

    except SQLAlchemyError:

        db.rollback()

        raise

    db.refresh(inventory)

    return inventory


def _raise_conflict(
    db: Session,
    message: str,
) -> None:

    db.rollback()

    raise ConflictError(message)


def _validate_stock_quantity(
    db: Session,
    stock_quantity: int,
    reserved_quantity: int,
) -> None:

    if stock_quantity < 0:

        _raise_conflict(
            db,
            "Stock quantity cannot be negative",
        )

    if stock_quantity > MAX_INVENTORY_QUANTITY:

        _raise_conflict(
            db,
            "Stock quantity exceeds the maximum "
            "supported inventory quantity",
        )

    if stock_quantity < reserved_quantity:

        _raise_conflict(
            db,
            "Stock quantity cannot be less than "
            "reserved quantity",
        )


# ==========================================
# CREATE INVENTORY
# ==========================================

def create_inventory(
    db: Session,
    payload: InventoryCreate,
) -> Inventory:

    _get_product_or_raise(
        db,
        payload.product_id,
    )

    statement = select(Inventory).where(
        Inventory.product_id == payload.product_id
    )

    existing_inventory = db.execute(
        statement
    ).scalar_one_or_none()

    if existing_inventory is not None:

        _raise_conflict(
            db,
            "Inventory already exists for this product",
        )

    inventory = Inventory(
        product_id=payload.product_id,
        stock_quantity=payload.stock_quantity,
        reserved_quantity=0,
        reorder_level=payload.reorder_level,
    )

    db.add(inventory)

    try:

        _commit_and_refresh(
            db,
            inventory,
        )

    except IntegrityError as exc:

        original_error = exc.orig

        sqlstate = (
            getattr(original_error, "sqlstate", None)
            or getattr(original_error, "pgcode", None)
        )

        if sqlstate == "23505":

            raise ConflictError(
                "Inventory already exists for this product"
            ) from exc

        raise

    logger.info(
        "Inventory created successfully"
    )

    return inventory


# ==========================================
# GET INVENTORY BY ID
# ==========================================

def get_inventory_by_id(
    db: Session,
    inventory_id: UUID,
) -> Inventory:

    return _get_inventory_or_raise(
        db,
        inventory_id,
    )


# ==========================================
# GET INVENTORY BY PRODUCT ID
# ==========================================

def get_inventory_by_product_id(
    db: Session,
    product_id: UUID,
) -> Inventory:

    statement = select(Inventory).where(
        Inventory.product_id == product_id
    )

    inventory = db.execute(
        statement
    ).scalar_one_or_none()

    if inventory is None:

        raise NotFoundError(
            "Inventory record not found for this product"
        )

    return inventory


# ==========================================
# GET INVENTORY BY PRODUCT CODE
# ==========================================

def get_inventory_by_product_code(
    db: Session,
    product_code: str,
) -> Inventory:

    normalized_code = (
        product_code.strip().upper()
    )

    statement = (
        select(Inventory)
        .join(
            Product,
            Inventory.product_id == Product.id,
        )
        .where(
            Product.product_code == normalized_code
        )
    )

    inventory = db.execute(
        statement
    ).scalar_one_or_none()

    if inventory is None:

        raise NotFoundError(
            "Inventory record not found for this product"
        )

    return inventory


# ==========================================
# LIST AND FILTER INVENTORY
# ==========================================

def list_inventory(
    db: Session,
    filters: InventoryFilter,
) -> InventoryListResponse:

    conditions = []

    available_quantity = (
        Inventory.stock_quantity
        - Inventory.reserved_quantity
    )

    if filters.product_id is not None:

        conditions.append(
            Inventory.product_id == filters.product_id
        )

    if filters.product_code is not None:

        conditions.append(
            Product.product_code == filters.product_code
        )

    if filters.status == InventoryStatus.OUT_OF_STOCK:

        conditions.append(
            available_quantity == 0
        )

    elif filters.status == InventoryStatus.LOW_STOCK:

        conditions.extend(
            [
                available_quantity > 0,
                available_quantity
                <= Inventory.reorder_level,
            ]
        )

    elif filters.status == InventoryStatus.IN_STOCK:

        conditions.append(
            available_quantity
            > Inventory.reorder_level
        )

    if filters.min_available is not None:

        conditions.append(
            available_quantity >= filters.min_available
        )

    if filters.max_available is not None:

        conditions.append(
            available_quantity <= filters.max_available
        )

    count_statement = (
        select(func.count(Inventory.id))
        .join(
            Product,
            Inventory.product_id == Product.id,
        )
        .where(*conditions)
    )

    total = db.execute(
        count_statement
    ).scalar_one()

    statement = (
        select(Inventory)
        .join(
            Product,
            Inventory.product_id == Product.id,
        )
        .where(*conditions)
        .order_by(
            Inventory.created_at.desc(),
            Inventory.id.asc(),
        )
        .offset(filters.offset)
        .limit(filters.limit)
    )

    inventory_records = db.execute(
        statement
    ).scalars().all()

    return InventoryListResponse(
        items=[
            InventoryResponse.model_validate(inventory)
            for inventory in inventory_records
        ],
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


# ==========================================
# UPDATE REORDER LEVEL
# ==========================================

def update_inventory(
    db: Session,
    inventory_id: UUID,
    payload: InventoryUpdate,
) -> Inventory:

    inventory = _get_inventory_or_raise(
        db,
        inventory_id,
        for_update=True,
    )

    inventory.reorder_level = (
        payload.reorder_level
    )

    _commit_and_refresh(
        db,
        inventory,
    )

    logger.info(
        "Inventory reorder level updated successfully"
    )

    return inventory


# ==========================================
# RESTOCK INVENTORY
# ==========================================

def restock_inventory(
    db: Session,
    inventory_id: UUID,
    payload: InventoryRestock,
) -> Inventory:

    inventory = _get_inventory_or_raise(
        db,
        inventory_id,
        for_update=True,
    )

    new_stock_quantity = (
        inventory.stock_quantity
        + payload.quantity
    )

    _validate_stock_quantity(
        db,
        new_stock_quantity,
        inventory.reserved_quantity,
    )

    inventory.stock_quantity = new_stock_quantity

    _commit_and_refresh(
        db,
        inventory,
    )

    logger.info(
        "Inventory restocked successfully"
    )

    return inventory


# ==========================================
# ADJUST PHYSICAL STOCK
# ==========================================

def adjust_inventory(
    db: Session,
    inventory_id: UUID,
    payload: InventoryAdjustment,
) -> Inventory:

    inventory = _get_inventory_or_raise(
        db,
        inventory_id,
        for_update=True,
    )

    new_stock_quantity = (
        inventory.stock_quantity
        + payload.quantity
    )

    _validate_stock_quantity(
        db,
        new_stock_quantity,
        inventory.reserved_quantity,
    )

    inventory.stock_quantity = new_stock_quantity

    _commit_and_refresh(
        db,
        inventory,
    )

    logger.info(
        "Inventory stock adjusted successfully"
    )

    return inventory


# ==========================================
# RESERVE INVENTORY
# ==========================================

def reserve_inventory(
    db: Session,
    inventory_id: UUID,
    payload: InventoryReserve,
) -> Inventory:

    # Retrieve the product identifier before acquiring
    # locks. Lock the product before the inventory row.

    product_id = db.execute(
        select(Inventory.product_id).where(
            Inventory.id == inventory_id
        )
    ).scalar_one_or_none()

    if product_id is None:

        raise NotFoundError(
            "Inventory record not found"
        )

    product = _get_product_or_raise(
        db,
        product_id,
        for_update=True,
    )

    if product.status != ProductStatus.ACTIVE:

        _raise_conflict(
            db,
            "Stock can only be reserved for active products",
        )

    inventory = _get_inventory_or_raise(
        db,
        inventory_id,
        for_update=True,
    )

    if payload.quantity > inventory.available_quantity:

        _raise_conflict(
            db,
            "Insufficient available stock",
        )

    inventory.reserved_quantity += payload.quantity

    _commit_and_refresh(
        db,
        inventory,
    )

    logger.info(
        "Inventory reserved successfully"
    )

    return inventory


# ==========================================
# RELEASE RESERVED INVENTORY
# ==========================================

def release_inventory(
    db: Session,
    inventory_id: UUID,
    payload: InventoryRelease,
) -> Inventory:

    inventory = _get_inventory_or_raise(
        db,
        inventory_id,
        for_update=True,
    )

    if payload.quantity > inventory.reserved_quantity:

        _raise_conflict(
            db,
            "Release quantity exceeds reserved quantity",
        )

    inventory.reserved_quantity -= payload.quantity

    _commit_and_refresh(
        db,
        inventory,
    )

    logger.info(
        "Reserved inventory released successfully"
    )

    return inventory


# ==========================================
# DEDUCT RESERVED INVENTORY
# ==========================================

def deduct_inventory(
    db: Session,
    inventory_id: UUID,
    payload: InventoryDeduct,
) -> Inventory:

    inventory = _get_inventory_or_raise(
        db,
        inventory_id,
        for_update=True,
    )

    if payload.quantity > inventory.reserved_quantity:

        _raise_conflict(
            db,
            "Deduction quantity exceeds reserved quantity",
        )

    new_stock_quantity = (
        inventory.stock_quantity
        - payload.quantity
    )

    new_reserved_quantity = (
        inventory.reserved_quantity
        - payload.quantity
    )

    _validate_stock_quantity(
        db,
        new_stock_quantity,
        new_reserved_quantity,
    )

    inventory.stock_quantity = new_stock_quantity

    inventory.reserved_quantity = new_reserved_quantity

    _commit_and_refresh(
        db,
        inventory,
    )

    logger.info(
        "Reserved inventory deducted successfully"
    )

    return inventory

    # ==========================================
# ORDER TRANSACTION INVENTORY FUNCTIONS
# ==========================================

def lock_inventory_by_product_id(
    db: Session,
    product_id: UUID,
) -> Inventory:

    statement = (
        select(Inventory)
        .where(
            Inventory.product_id == product_id
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    inventory = db.execute(
        statement
    ).scalar_one_or_none()

    if inventory is None:

        raise NotFoundError(
            f"Inventory not found for product {product_id}"
        )

    return inventory


def reserve_stock_for_order(
    inventory: Inventory,
    quantity: int,
) -> None:

    if quantity <= 0:

        raise ConflictError(
            "Reservation quantity must be positive"
        )

    if quantity > inventory.available_quantity:

        raise ConflictError(
            f"Insufficient available stock for "
            f"product {inventory.product_id}"
        )

    inventory.reserved_quantity += quantity


def release_stock_for_order(
    inventory: Inventory,
    quantity: int,
) -> None:

    if quantity <= 0:

        raise ConflictError(
            "Release quantity must be positive"
        )

    if quantity > inventory.reserved_quantity:

        raise ConflictError(
            "Insufficient reserved stock to release"
        )

    inventory.reserved_quantity -= quantity


def deduct_stock_for_order(
    inventory: Inventory,
    quantity: int,
) -> None:

    if quantity <= 0:

        raise ConflictError(
            "Deduction quantity must be positive"
        )

    if quantity > inventory.reserved_quantity:

        raise ConflictError(
            "Insufficient reserved stock to deduct"
        )

    if quantity > inventory.stock_quantity:

        raise ConflictError(
            "Insufficient physical stock to deduct"
        )

    inventory.stock_quantity -= quantity

    inventory.reserved_quantity -= quantity
