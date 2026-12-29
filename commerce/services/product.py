
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from common.exceptions import ConflictError, NotFoundError
from common.logging import get_logger

from commerce.enums import ProductStatus
from commerce.models.product import Product
from commerce.schemas.product import (
    ProductCreate,
    ProductUpdate,
    ProductStatusUpdate,
    ProductFilter,
    ProductListResponse,
    ProductResponse,
)


logger = get_logger(__name__)


# --------------------------------------------------
# Product lifecycle transition rules
# --------------------------------------------------

ALLOWED_STATUS_TRANSITIONS = {
    ProductStatus.ACTIVE: {
        ProductStatus.INACTIVE,
        ProductStatus.DISCONTINUED,
    },
    ProductStatus.INACTIVE: {
        ProductStatus.ACTIVE,
        ProductStatus.DISCONTINUED,
    },
    ProductStatus.DISCONTINUED: set(),
}


# --------------------------------------------------
# Internal helper functions
# --------------------------------------------------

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
        raise NotFoundError("Product not found")

    return product


def _escape_search_pattern(value: str) -> str:

    return (
        value
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def _commit_and_refresh(
    db: Session,
    product: Product,
) -> Product:

    try:
        db.commit()

    except SQLAlchemyError:
        db.rollback()
        raise

    db.refresh(product)

    return product


# --------------------------------------------------
# Create product
# --------------------------------------------------

def create_product(
    db: Session,
    payload: ProductCreate,
) -> Product:

    statement = select(Product).where(
        Product.product_code == payload.product_code
    )

    existing_product = db.execute(
        statement
    ).scalar_one_or_none()

    if existing_product is not None:
        raise ConflictError(
            "A product with this product code already exists"
        )

    product = Product(
        **payload.model_dump(),
        status=ProductStatus.ACTIVE,
    )

    db.add(product)

    try:
        _commit_and_refresh(db, product)

    except IntegrityError as exc:

        original_error = exc.orig

        sqlstate = (
            getattr(original_error, "sqlstate", None)
            or getattr(original_error, "pgcode", None)
        )

        if sqlstate == "23505":
            raise ConflictError(
                "A product with this product code already exists"
            ) from exc

        raise

    logger.info("Product created successfully")

    return product


# --------------------------------------------------
# Get product by UUID
# --------------------------------------------------

def get_product_by_id(
    db: Session,
    product_id: UUID,
) -> Product:

    return _get_product_or_raise(
        db,
        product_id,
    )


# --------------------------------------------------
# Get product by product code
# --------------------------------------------------

def get_product_by_code(
    db: Session,
    product_code: str,
) -> Product:

    normalized_code = product_code.strip().upper()

    statement = select(Product).where(
        Product.product_code == normalized_code
    )

    product = db.execute(
        statement
    ).scalar_one_or_none()

    if product is None:
        raise NotFoundError("Product not found")

    return product


# --------------------------------------------------
# Search, filter and paginate products
# --------------------------------------------------

def list_products(
    db: Session,
    filters: ProductFilter,
) -> ProductListResponse:

    conditions = []

    # Keyword search
    if filters.search is not None:

        escaped_search = _escape_search_pattern(
            filters.search
        )

        search_pattern = f"%{escaped_search}%"

        conditions.append(
            or_(
                Product.name.ilike(
                    search_pattern,
                    escape="\\",
                ),
                Product.product_code.ilike(
                    search_pattern,
                    escape="\\",
                ),
                Product.description.ilike(
                    search_pattern,
                    escape="\\",
                ),
            )
        )

    # Category filter
    if filters.category is not None:

        conditions.append(
            func.lower(Product.category)
            == filters.category.lower()
        )

    # Product status filter
    if filters.status is not None:

        conditions.append(
            Product.status == filters.status
        )

    # Minimum price filter
    if filters.min_price is not None:

        conditions.append(
            Product.price >= filters.min_price
        )

    # Maximum price filter
    if filters.max_price is not None:

        conditions.append(
            Product.price <= filters.max_price
        )

    # Count matching products
    count_statement = (
        select(func.count(Product.id))
        .where(*conditions)
    )

    total = db.execute(
        count_statement
    ).scalar_one()

    # Retrieve matching products
    statement = (
        select(Product)
        .where(*conditions)
        .order_by(
            Product.created_at.desc(),
            Product.id.asc(),
        )
        .offset(filters.offset)
        .limit(filters.limit)
    )

    products = db.execute(
        statement
    ).scalars().all()

    return ProductListResponse(
        items=[
            ProductResponse.model_validate(product)
            for product in products
        ],
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


# --------------------------------------------------
# Update product information
# --------------------------------------------------

def update_product(
    db: Session,
    product_id: UUID,
    payload: ProductUpdate,
) -> Product:

    product = _get_product_or_raise(
        db,
        product_id,
        for_update=True,
    )

    update_data = payload.model_dump(
        exclude_unset=True
    )

    for field_name, field_value in update_data.items():

        setattr(
            product,
            field_name,
            field_value,
        )

    _commit_and_refresh(db, product)

    logger.info("Product updated successfully")

    return product


# --------------------------------------------------
# Update product status
# --------------------------------------------------

def update_product_status(
    db: Session,
    product_id: UUID,
    payload: ProductStatusUpdate,
) -> Product:

    product = _get_product_or_raise(
        db,
        product_id,
        for_update=True,
    )

    current_status = product.status

    new_status = payload.status

    # Idempotent status update
    if current_status == new_status:

        db.commit()

        db.refresh(product)

        return product

    allowed_statuses = ALLOWED_STATUS_TRANSITIONS[
        current_status
    ]

    if new_status not in allowed_statuses:

        db.rollback()

        raise ConflictError(
            f"Cannot change product status from "
            f"{current_status.value} to "
            f"{new_status.value}"
        )

    product.status = new_status

    _commit_and_refresh(db, product)

    logger.info("Product status updated successfully")

    return product
