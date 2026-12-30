
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from commerce.database import SessionLocal

from commerce.enums import InventoryStatus

from commerce.models.inventory import Inventory
from commerce.models.product import Product

from commerce.schemas.inventory import (
    InventoryCreate,
    MAX_INVENTORY_QUANTITY,
)

from commerce.seeds.inventory_data import (
    INVENTORY_DATA,
)


EXPECTED_STATUS_COUNTS = {
    InventoryStatus.IN_STOCK: 30,
    InventoryStatus.LOW_STOCK: 10,
    InventoryStatus.OUT_OF_STOCK: 10,
}


EXPECTED_CATEGORY_COUNTS = {
    "Electronics": 10,
    "Accessories": 10,
    "Fashion": 10,
    "Home & Kitchen": 10,
    "Sports & Fitness": 10,
}


# ==========================================
# CALCULATE INVENTORY STATUS
# ==========================================

def calculate_inventory_status(
    stock_quantity: int,
    reserved_quantity: int,
    reorder_level: int,
) -> InventoryStatus:

    available_quantity = (
        stock_quantity - reserved_quantity
    )

    if available_quantity == 0:

        return InventoryStatus.OUT_OF_STOCK

    if available_quantity <= reorder_level:

        return InventoryStatus.LOW_STOCK

    return InventoryStatus.IN_STOCK


# ==========================================
# VALIDATE SEED DATA
# ==========================================

def validate_seed_data() -> None:

    if len(INVENTORY_DATA) != 50:

        raise ValueError(
            "Inventory seed dataset must contain "
            "exactly 50 records"
        )

    product_codes = [
        record["product_code"]
        for record in INVENTORY_DATA
    ]

    if len(product_codes) != len(set(product_codes)):

        raise ValueError(
            "Duplicate product codes found "
            "in inventory seed data"
        )

    status_counts = Counter()

    for record in INVENTORY_DATA:

        stock_quantity = record["stock_quantity"]

        reserved_quantity = record[
            "reserved_quantity"
        ]

        reorder_level = record["reorder_level"]

        quantities = {
            "stock_quantity": stock_quantity,
            "reserved_quantity": reserved_quantity,
            "reorder_level": reorder_level,
        }

        for field_name, value in quantities.items():

            if (
                type(value) is not int
                or value < 0
                or value > MAX_INVENTORY_QUANTITY
            ):

                raise ValueError(
                    f"Invalid {field_name} for "
                    f"{record['product_code']}"
                )

        if reserved_quantity > stock_quantity:

            raise ValueError(
                f"Reserved quantity exceeds stock "
                f"for {record['product_code']}"
            )

        if reserved_quantity != 0:

            raise ValueError(
                "Initial reserved quantity must be zero"
            )

        inventory_status = calculate_inventory_status(
            stock_quantity=stock_quantity,
            reserved_quantity=reserved_quantity,
            reorder_level=reorder_level,
        )

        status_counts[inventory_status] += 1

    if status_counts != EXPECTED_STATUS_COUNTS:

        raise ValueError(
            f"Invalid inventory status distribution: "
            f"{status_counts}"
        )


# ==========================================
# SEED INVENTORY
# ==========================================

def seed_inventory() -> None:

    validate_seed_data()

    product_codes = [
        record["product_code"]
        for record in INVENTORY_DATA
    ]

    with SessionLocal() as db:

        try:

            # Retrieve existing product records.

            products = db.execute(
                select(Product).where(
                    Product.product_code.in_(
                        product_codes
                    )
                )
            ).scalars().all()

            product_mapping = {
                product.product_code: product
                for product in products
            }

            # Verify all required products exist.

            missing_product_codes = sorted(
                set(product_codes)
                - set(product_mapping.keys())
            )

            if missing_product_codes:

                raise ValueError(
                    "Required products are missing: "
                    f"{missing_product_codes}. "
                    "Run product seeding first."
                )

            # Verify category distribution.

            category_counts = Counter(
                product.category
                for product in products
            )

            if category_counts != EXPECTED_CATEGORY_COUNTS:

                raise ValueError(
                    "Unexpected product category "
                    f"distribution: {category_counts}"
                )

            # Prepare validated inventory records.

            inventory_records = []

            for record in INVENTORY_DATA:

                product = product_mapping[
                    record["product_code"]
                ]

                validated_inventory = (
                    InventoryCreate.model_validate(
                        {
                            "product_id": product.id,
                            "stock_quantity": record[
                                "stock_quantity"
                            ],
                            "reorder_level": record[
                                "reorder_level"
                            ],
                        }
                    )
                )

                inventory_records.append(
                    {
                        **validated_inventory.model_dump(),
                        "reserved_quantity": record[
                            "reserved_quantity"
                        ],
                    }
                )

            # Insert inventory without overwriting
            # existing inventory records.

            statement = (
                insert(Inventory)
                .values(inventory_records)
                .on_conflict_do_nothing(
                    index_elements=["product_id"]
                )
                .returning(Inventory.product_id)
            )

            inserted_product_ids = db.execute(
                statement
            ).scalars().all()

            inserted_count = len(
                inserted_product_ids
            )

            db.commit()

        except (SQLAlchemyError, ValueError):

            db.rollback()

            print(
                "Inventory seeding failed. "
                "Transaction rolled back."
            )

            raise

        # ======================================
        # DATABASE STATISTICS
        # ======================================

        skipped_count = (
            len(inventory_records) - inserted_count
        )

        total_inventory = db.execute(
            select(func.count(Inventory.id))
        ).scalar_one()

        inventory_rows = db.execute(
            select(Inventory)
            .join(
                Product,
                Inventory.product_id == Product.id,
            )
            .where(
                Product.product_code.in_(product_codes)
            )
        ).scalars().all()

        status_counts = Counter(
            inventory.status
            for inventory in inventory_rows
        )

        total_stock = sum(
            inventory.stock_quantity
            for inventory in inventory_rows
        )

        total_reserved = sum(
            inventory.reserved_quantity
            for inventory in inventory_rows
        )

        total_available = sum(
            inventory.available_quantity
            for inventory in inventory_rows
        )

        category_results = db.execute(
            select(
                Product.category,
                func.count(Inventory.id),
            )
            .join(
                Inventory,
                Inventory.product_id == Product.id,
            )
            .where(
                Product.product_code.in_(product_codes)
            )
            .group_by(Product.category)
            .order_by(Product.category)
        ).all()

        # ======================================
        # DISPLAY SEEDING RESULTS
        # ======================================

        print("\n" + "=" * 60)

        print("NOVACART INVENTORY DATABASE SEEDING")

        print("=" * 60)

        print(
            f"Seed records processed  : "
            f"{len(inventory_records)}"
        )

        print(
            f"New records inserted    : "
            f"{inserted_count}"
        )

        print(
            f"Existing records skipped: "
            f"{skipped_count}"
        )

        print(
            f"Total database inventory: "
            f"{total_inventory}"
        )

        print("\nCATEGORY DISTRIBUTION")

        for category, count in category_results:

            print(f"{category:<25}: {count}")

        print("\nINVENTORY STATUS DISTRIBUTION")

        for inventory_status in InventoryStatus:

            print(
                f"{inventory_status.value:<25}: "
                f"{status_counts.get(inventory_status, 0)}"
            )

        print("\nSTOCK SUMMARY")

        print(
            f"Total physical stock : {total_stock}"
        )

        print(
            f"Total reserved stock : {total_reserved}"
        )

        print(
            f"Total available stock: {total_available}"
        )

        if status_counts != EXPECTED_STATUS_COUNTS:

            print(
                "\nWARNING: Existing inventory differs "
                "from the original seed distribution."
            )

        print(
            "\nInventory seeding completed successfully."
        )

        print("=" * 60)


if __name__ == "__main__":

    seed_inventory()
