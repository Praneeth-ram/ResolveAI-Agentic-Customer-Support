
from collections import Counter

from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from commerce.database import SessionLocal
from commerce.enums import ProductStatus
from commerce.models.product import Product
from commerce.schemas.product import ProductCreate
from commerce.seeds.product_data import PRODUCT_DATA


EXPECTED_CATEGORY_COUNTS = {
    "Electronics": 10,
    "Accessories": 10,
    "Fashion": 10,
    "Home & Kitchen": 10,
    "Sports & Fitness": 10,
}


EXPECTED_STATUS_COUNTS = {
    ProductStatus.ACTIVE: 40,
    ProductStatus.INACTIVE: 6,
    ProductStatus.DISCONTINUED: 4,
}


def validate_seed_data() -> list[dict]:

    validated_products = []

    for product_data in PRODUCT_DATA:

        data = product_data.copy()

        product_status = ProductStatus(
            data.pop("status")
        )

        validated_product = ProductCreate.model_validate(
            data
        )

        validated_products.append(
            {
                **validated_product.model_dump(),
                "status": product_status,
            }
        )

    product_codes = [
        product["product_code"]
        for product in validated_products
    ]

    if len(product_codes) != len(set(product_codes)):
        raise ValueError(
            "Duplicate product codes found in seed data"
        )

    if len(validated_products) != 50:
        raise ValueError(
            "Product seed dataset must contain 50 products"
        )

    category_counts = Counter(
        product["category"]
        for product in validated_products
    )

    if category_counts != EXPECTED_CATEGORY_COUNTS:
        raise ValueError(
            f"Invalid category distribution: "
            f"{category_counts}"
        )

    status_counts = Counter(
        product["status"]
        for product in validated_products
    )

    if status_counts != EXPECTED_STATUS_COUNTS:
        raise ValueError(
            f"Invalid status distribution: "
            f"{status_counts}"
        )

    return validated_products


def seed_products() -> None:

    validated_products = validate_seed_data()

    inserted_count = 0

    with SessionLocal() as db:

        try:

            statement = (
                insert(Product)
                .values(validated_products)
                .on_conflict_do_nothing(
                    index_elements=["product_code"]
                )
                .returning(Product.product_code)
            )

            inserted_codes = db.execute(
                statement
            ).scalars().all()

            inserted_count = len(inserted_codes)

            db.commit()

        except SQLAlchemyError:

            db.rollback()

            print(
                "Product seeding failed. "
                "Transaction rolled back."
            )

            raise

        skipped_count = (
            len(validated_products) - inserted_count
        )

        total_products = db.execute(
            select(func.count(Product.id))
        ).scalar_one()

        category_results = db.execute(
            select(
                Product.category,
                func.count(Product.id),
            )
            .group_by(Product.category)
            .order_by(Product.category)
        ).all()

        status_results = db.execute(
            select(
                Product.status,
                func.count(Product.id),
            )
            .group_by(Product.status)
        ).all()

        status_counts = dict(status_results)

        print("\n" + "=" * 55)
        print("NOVACART PRODUCT DATABASE SEEDING")
        print("=" * 55)

        print(
            f"Seed records processed : "
            f"{len(validated_products)}"
        )

        print(
            f"New products inserted  : "
            f"{inserted_count}"
        )

        print(
            f"Existing codes skipped : "
            f"{skipped_count}"
        )

        print(
            f"Total database products: "
            f"{total_products}"
        )

        print("\nCATEGORY DISTRIBUTION")

        for category, count in category_results:

            print(
                f"{category:<25} : {count}"
            )

        print("\nSTATUS DISTRIBUTION")

        for product_status in ProductStatus:

            print(
                f"{product_status.value:<25} : "
                f"{status_counts.get(product_status, 0)}"
            )

        print("\nProduct seeding completed successfully.")
        print("=" * 55)


if __name__ == "__main__":

    seed_products()
