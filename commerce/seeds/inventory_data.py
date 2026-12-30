
def build_inventory(
    product_code: str,
    stock_quantity: int,
    reserved_quantity: int = 0,
    reorder_level: int = 5,
) -> dict:

    return {
        "product_code": product_code,
        "stock_quantity": stock_quantity,
        "reserved_quantity": reserved_quantity,
        "reorder_level": reorder_level,
    }


INVENTORY_DATA = [

    # ==========================================
    # ELECTRONICS — 10 PRODUCTS
    # ==========================================

    build_inventory("PRD-1001", 45, 0, 10),
    build_inventory("PRD-1002", 32, 0, 10),
    build_inventory("PRD-1003", 25, 0, 5),
    build_inventory("PRD-1004", 18, 0, 5),
    build_inventory("PRD-1016", 12, 0, 5),
    build_inventory("PRD-1017", 30, 0, 8),
    build_inventory("PRD-1018", 3, 0, 5),
    build_inventory("PRD-1019", 2, 0, 5),
    build_inventory("PRD-1020", 0, 0, 5),
    build_inventory("PRD-1021", 0, 0, 5),

    # ==========================================
    # ACCESSORIES — 10 PRODUCTS
    # ==========================================

    build_inventory("PRD-1005", 35, 0, 10),
    build_inventory("PRD-1006", 150, 0, 20),
    build_inventory("PRD-1007", 80, 0, 15),
    build_inventory("PRD-1022", 60, 0, 10),
    build_inventory("PRD-1023", 120, 0, 20),
    build_inventory("PRD-1024", 200, 0, 25),
    build_inventory("PRD-1025", 5, 0, 10),
    build_inventory("PRD-1026", 4, 0, 8),
    build_inventory("PRD-1027", 0, 0, 5),
    build_inventory("PRD-1028", 0, 0, 5),

    # ==========================================
    # FASHION — 10 PRODUCTS
    # ==========================================

    build_inventory("PRD-1008", 75, 0, 15),
    build_inventory("PRD-1009", 65, 0, 10),
    build_inventory("PRD-1010", 250, 0, 30),
    build_inventory("PRD-1029", 55, 0, 10),
    build_inventory("PRD-1030", 110, 0, 20),
    build_inventory("PRD-1031", 85, 0, 15),
    build_inventory("PRD-1032", 6, 0, 10),
    build_inventory("PRD-1033", 3, 0, 5),
    build_inventory("PRD-1034", 0, 0, 5),
    build_inventory("PRD-1035", 0, 0, 5),

    # ==========================================
    # HOME & KITCHEN — 10 PRODUCTS
    # ==========================================

    build_inventory("PRD-1011", 40, 0, 8),
    build_inventory("PRD-1012", 90, 0, 15),
    build_inventory("PRD-1013", 35, 0, 8),
    build_inventory("PRD-1036", 180, 0, 25),
    build_inventory("PRD-1037", 45, 0, 10),
    build_inventory("PRD-1038", 70, 0, 15),
    build_inventory("PRD-1039", 4, 0, 8),
    build_inventory("PRD-1040", 2, 0, 5),
    build_inventory("PRD-1041", 0, 0, 5),
    build_inventory("PRD-1042", 0, 0, 5),

    # ==========================================
    # SPORTS & FITNESS — 10 PRODUCTS
    # ==========================================

    build_inventory("PRD-1014", 55, 0, 10),
    build_inventory("PRD-1015", 120, 0, 20),
    build_inventory("PRD-1043", 95, 0, 15),
    build_inventory("PRD-1044", 80, 0, 15),
    build_inventory("PRD-1045", 60, 0, 10),
    build_inventory("PRD-1046", 35, 0, 8),
    build_inventory("PRD-1047", 5, 0, 10),
    build_inventory("PRD-1048", 3, 0, 5),
    build_inventory("PRD-1049", 0, 0, 5),
    build_inventory("PRD-1050", 0, 0, 5),
]
