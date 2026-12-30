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