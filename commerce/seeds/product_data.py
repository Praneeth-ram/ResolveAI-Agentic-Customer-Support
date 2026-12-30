
from decimal import Decimal

from commerce.enums import ProductStatus


def build_product(
    product_code: str,
    name: str,
    description: str,
    category: str,
    price: str,
    status: ProductStatus = ProductStatus.ACTIVE,
) -> dict:

    return {
        "product_code": product_code,
        "name": name,
        "description": description,
        "category": category,
        "price": Decimal(price),
        "currency": "INR",
        "status": status,
    }


PRODUCT_DATA = [

    # ==============================================
    # ELECTRONICS — 10 PRODUCTS
    # ==============================================

    build_product(
        "PRD-1001",
        "Apple iPhone 16",
        "128GB smartphone with A18 processor, "
        "6.1-inch display, dual rear camera and "
        "USB-C charging.",
        "Electronics",
        "79900.00",
    ),

    build_product(
        "PRD-1002",
        "Samsung Galaxy S24",
        "256GB Android smartphone with AMOLED display, "
        "5G connectivity and triple rear camera.",
        "Electronics",
        "64999.00",
    ),

    build_product(
        "PRD-1003",
        "Dell Inspiron 15",
        "15.6-inch laptop with Intel Core i5 processor, "
        "16GB RAM and 512GB SSD. Suitable for office "
        "work, programming and everyday computing.",
        "Electronics",
        "54999.00",
    ),

    build_product(
        "PRD-1004",
        "Lenovo IdeaPad Slim 3",
        "Lightweight 15.6-inch laptop with 8GB RAM "
        "and 512GB SSD. Suitable for students, "
        "online classes and productivity.",
        "Electronics",
        "42999.00",
    ),

    build_product(
        "PRD-1016",
        "HP Pavilion 14",
        "14-inch portable laptop with Intel Core i5, "
        "16GB RAM and 512GB SSD storage.",
        "Electronics",
        "61999.00",
    ),

    build_product(
        "PRD-1017",
        "Samsung Galaxy Tab A9 Plus",
        "11-inch Android tablet with 128GB storage, "
        "Wi-Fi connectivity and multimedia support.",
        "Electronics",
        "21999.00",
    ),

    build_product(
        "PRD-1018",
        "LG 43-inch 4K Smart TV",
        "43-inch Ultra HD smart television with "
        "streaming applications, HDMI and Wi-Fi.",
        "Electronics",
        "32999.00",
    ),

    build_product(
        "PRD-1019",
        "Canon EOS R50",
        "Mirrorless digital camera with 24.2MP sensor "
        "and 4K video recording.",
        "Electronics",
        "65999.00",
    ),

    build_product(
        "PRD-1020",
        "OnePlus Nord CE 3",
        "Android smartphone with AMOLED display, "
        "128GB storage and fast charging.",
        "Electronics",
        "24999.00",
        ProductStatus.INACTIVE,
    ),

    build_product(
        "PRD-1021",
        "Apple iPhone 12",
        "64GB smartphone with A14 Bionic processor, "
        "OLED display and dual rear camera.",
        "Electronics",
        "39999.00",
        ProductStatus.DISCONTINUED,
    ),

    # ==============================================
    # ACCESSORIES — 10 PRODUCTS
    # ==============================================

    build_product(
        "PRD-1005",
        "Sony WH-1000XM5",
        "Wireless over-ear headphones with active "
        "noise cancellation, Bluetooth connectivity "
        "and rechargeable battery.",
        "Accessories",
        "24990.00",
    ),

    build_product(
        "PRD-1006",
        "Logitech Wireless Mouse",
        "Compact ergonomic wireless mouse with "
        "USB receiver for laptops and desktops.",
        "Accessories",
        "1499.00",
    ),

    build_product(
        "PRD-1007",
        "Anker 20000mAh Power Bank",
        "Portable rechargeable power bank with "
        "20000mAh capacity and USB charging ports.",
        "Accessories",
        "2999.00",
    ),

    build_product(
        "PRD-1022",
        "JBL Tune 770NC",
        "Bluetooth over-ear headphones with adaptive "
        "noise cancellation and foldable design.",
        "Accessories",
        "5999.00",
    ),

    build_product(
        "PRD-1023",
        "Samsung 25W USB-C Charger",
        "Compact USB-C wall adapter supporting "
        "compatible fast-charging devices.",
        "Accessories",
        "1299.00",
    ),

    build_product(
        "PRD-1024",
        "SanDisk Ultra 128GB USB Drive",
        "Portable 128GB USB flash drive for "
        "document storage and file transfers.",
        "Accessories",
        "999.00",
    ),

    build_product(
        "PRD-1025",
        "Logitech K380 Keyboard",
        "Compact Bluetooth keyboard supporting "
        "multiple compatible devices.",
        "Accessories",
        "2799.00",
    ),

    build_product(
        "PRD-1026",
        "Belkin USB-C Hub",
        "Multiport USB-C adapter with HDMI, USB "
        "and compatible power delivery support.",
        "Accessories",
        "3999.00",
    ),

    build_product(
        "PRD-1027",
        "boAt Airdopes 141",
        "True wireless Bluetooth earbuds with "
        "portable charging case and microphone.",
        "Accessories",
        "1499.00",
        ProductStatus.INACTIVE,
    ),

    build_product(
        "PRD-1028",
        "Logitech C270 Webcam",
        "HD USB webcam with built-in microphone "
        "for online meetings and video calls.",
        "Accessories",
        "1999.00",
        ProductStatus.DISCONTINUED,
    ),

    # ==============================================
    # FASHION — 10 PRODUCTS
    # ==============================================

    build_product(
        "PRD-1008",
        "Nike Running Shoes",
        "Lightweight running footwear with breathable "
        "mesh upper and cushioned sole. UK size 8.",
        "Fashion",
        "4999.00",
    ),

    build_product(
        "PRD-1009",
        "Levi's Slim Fit Jeans",
        "Slim-fit blue denim jeans with stretch fabric. "
        "Waist size 32 inches.",
        "Fashion",
        "2499.00",
    ),

    build_product(
        "PRD-1010",
        "Cotton Casual T-Shirt",
        "Regular-fit black cotton T-shirt with "
        "round neck and short sleeves. Size M.",
        "Fashion",
        "799.00",
    ),

    build_product(
        "PRD-1029",
        "Adidas Training Shoes",
        "Breathable athletic training footwear with "
        "rubber outsole. UK size 9.",
        "Fashion",
        "3999.00",
    ),

    build_product(
        "PRD-1030",
        "Puma Sports T-Shirt",
        "Lightweight moisture-wicking sports T-shirt "
        "suitable for workouts. Size L.",
        "Fashion",
        "1299.00",
    ),

    build_product(
        "PRD-1031",
        "Allen Solly Formal Shirt",
        "White slim-fit formal shirt suitable "
        "for professional environments. Size 40.",
        "Fashion",
        "1799.00",
    ),

    build_product(
        "PRD-1032",
        "American Tourister Backpack",
        "30-litre backpack with padded laptop "
        "compartment and multiple storage pockets.",
        "Fashion",
        "2199.00",
    ),

    build_product(
        "PRD-1033",
        "Fastrack Analog Watch",
        "Analog wristwatch with stainless steel "
        "case and adjustable strap.",
        "Fashion",
        "2999.00",
    ),

    build_product(
        "PRD-1034",
        "Roadster Denim Jacket",
        "Blue casual denim jacket with button "
        "closure and front pockets. Size L.",
        "Fashion",
        "1999.00",
        ProductStatus.INACTIVE,
    ),

    build_product(
        "PRD-1035",
        "Woodland Casual Sandals",
        "Outdoor casual sandals with adjustable "
        "straps and durable sole. UK size 8.",
        "Fashion",
        "2499.00",
        ProductStatus.DISCONTINUED,
    ),

    # ==============================================
    # HOME & KITCHEN — 10 PRODUCTS
    # ==============================================

    build_product(
        "PRD-1011",
        "Philips Air Fryer",
        "Digital air fryer with temperature control "
        "for low-oil cooking and food preparation.",
        "Home & Kitchen",
        "8999.00",
    ),

    build_product(
        "PRD-1012",
        "Prestige Electric Kettle",
        "1.5-litre stainless steel electric kettle "
        "with automatic shut-off.",
        "Home & Kitchen",
        "1299.00",
    ),

    build_product(
        "PRD-1013",
        "Bosch Mixer Grinder",
        "750W kitchen mixer grinder with multiple "
        "jars for blending and grinding.",
        "Home & Kitchen",
        "5999.00",
    ),

    build_product(
        "PRD-1036",
        "Milton Thermosteel Bottle",
        "1-litre insulated stainless steel bottle "
        "for hot and cold beverages.",
        "Home & Kitchen",
        "1199.00",
    ),

    build_product(
        "PRD-1037",
        "Pigeon Induction Cooktop",
        "1800W induction cooktop with digital "
        "controls and preset cooking modes.",
        "Home & Kitchen",
        "2499.00",
    ),

    build_product(
        "PRD-1038",
        "Hawkins Pressure Cooker",
        "5-litre aluminium pressure cooker suitable "
        "for everyday household cooking.",
        "Home & Kitchen",
        "2299.00",
    ),

    build_product(
        "PRD-1039",
        "Bajaj Room Heater",
        "Compact electric room heater with "
        "adjustable heat settings.",
        "Home & Kitchen",
        "1899.00",
    ),

    build_product(
        "PRD-1040",
        "Eureka Forbes Vacuum Cleaner",
        "Household dry vacuum cleaner with "
        "multiple cleaning attachments.",
        "Home & Kitchen",
        "6499.00",
    ),

    build_product(
        "PRD-1041",
        "Wonderchef Non-Stick Cookware Set",
        "Three-piece non-stick cookware set "
        "for everyday kitchen use.",
        "Home & Kitchen",
        "2999.00",
        ProductStatus.INACTIVE,
    ),

    build_product(
        "PRD-1042",
        "Usha Electric Rice Cooker",
        "1.8-litre electric rice cooker with "
        "automatic cooking and keep-warm function.",
        "Home & Kitchen",
        "2799.00",
        ProductStatus.DISCONTINUED,
    ),

    # ==============================================
    # SPORTS & FITNESS — 10 PRODUCTS
    # ==============================================

    build_product(
        "PRD-1014",
        "Adjustable Dumbbell Set",
        "Adjustable 20kg dumbbell set suitable "
        "for home strength training.",
        "Sports & Fitness",
        "3499.00",
    ),

    build_product(
        "PRD-1015",
        "Anti-Slip Yoga Mat",
        "6mm exercise mat with textured anti-slip "
        "surface for yoga and floor workouts.",
        "Sports & Fitness",
        "899.00",
    ),

    build_product(
        "PRD-1043",
        "Resistance Band Set",
        "Five resistance bands with different "
        "tension levels for home exercise.",
        "Sports & Fitness",
        "999.00",
    ),

    build_product(
        "PRD-1044",
        "Cosco Football",
        "Size 5 football with durable synthetic "
        "outer material for outdoor play.",
        "Sports & Fitness",
        "799.00",
    ),

    build_product(
        "PRD-1045",
        "Yonex Badminton Racket",
        "Lightweight badminton racket suitable "
        "for recreational and practice sessions.",
        "Sports & Fitness",
        "1999.00",
    ),

    build_product(
        "PRD-1046",
        "SG Cricket Bat",
        "Full-size cricket bat suitable for "
        "practice and recreational cricket.",
        "Sports & Fitness",
        "2499.00",
    ),

    build_product(
        "PRD-1047",
        "Digital Skipping Rope",
        "Adjustable skipping rope with digital "
        "jump counter for cardio workouts.",
        "Sports & Fitness",
        "699.00",
    ),

    build_product(
        "PRD-1048",
        "Fitness Foam Roller",
        "Textured foam roller for stretching "
        "and post-workout muscle recovery.",
        "Sports & Fitness",
        "1199.00",
    ),

    build_product(
        "PRD-1049",
        "Adjustable Hand Grip",
        "Adjustable resistance hand grip "
        "for forearm and grip training.",
        "Sports & Fitness",
        "499.00",
        ProductStatus.INACTIVE,
    ),

    build_product(
        "PRD-1050",
        "Home Exercise Bike",
        "Stationary exercise bike with adjustable "
        "resistance and digital workout display.",
        "Sports & Fitness",
        "12999.00",
        ProductStatus.INACTIVE,
    ),
]
