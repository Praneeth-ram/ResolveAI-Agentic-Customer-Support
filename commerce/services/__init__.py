from commerce.services.product import (
    create_product,
    get_product_by_id,
    get_product_by_code,
    list_products,
    update_product,
    update_product_status,
)
from commerce.services.inventory import (
    create_inventory,
    get_inventory_by_id,
    get_inventory_by_product_id,
    get_inventory_by_product_code,
    list_inventory,
    update_inventory,
    restock_inventory,
    adjust_inventory,
    reserve_inventory,
    release_inventory,
    deduct_inventory,
)