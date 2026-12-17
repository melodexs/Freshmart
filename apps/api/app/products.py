"""Product catalog: single source of truth on the server.
The frontend fetches this list; it never trusts prices sent by the browser.
"""

from __future__ import annotations

PRODUCTS: list[dict] = [
    {
        "id": "p1",
        "name": "Local Rice",
        "cat": "Foodstuff",
        "emoji": "🍚",
        "options": [
            {"label": "1 cup", "price": 400},
            {"label": "5 cups", "price": 1900},
            {"label": "10 cups", "price": 3700},
            {"label": "20 cups", "price": 7200},
        ],
    },
    {
        "id": "p2",
        "name": "Semovita",
        "cat": "Foodstuff",
        "emoji": "🌾",
        "options": [
            {"label": "1 kg", "price": 1100},
            {"label": "2 kg", "price": 2100},
            {"label": "5 kg", "price": 5000},
            {"label": "10 kg", "price": 9800},
        ],
    },
    {
        "id": "p3",
        "name": "Garri (Ijebu)",
        "cat": "Foodstuff",
        "emoji": "🥣",
        "options": [
            {"label": "1 cup", "price": 300},
            {"label": "5 cups", "price": 1400},
            {"label": "10 cups", "price": 2700},
            {"label": "20 cups", "price": 5200},
        ],
    },
    {
        "id": "p4",
        "name": "Beans (Oloyin)",
        "cat": "Foodstuff",
        "emoji": "🫘",
        "options": [
            {"label": "1 cup", "price": 600},
            {"label": "5 cups", "price": 2800},
            {"label": "10 cups", "price": 5400},
        ],
    },
    {
        "id": "p5",
        "name": "Palm Oil",
        "cat": "Foodstuff",
        "emoji": "🛢️",
        "options": [
            {"label": "1 cup", "price": 500},
            {"label": "½ litre", "price": 1000},
            {"label": "1 litre", "price": 1800},
            {"label": "2 litres", "price": 3500},
        ],
    },
    {
        "id": "p6",
        "name": "Groundnut Oil",
        "cat": "Foodstuff",
        "emoji": "🫗",
        "options": [
            {"label": "1 cup", "price": 600},
            {"label": "½ litre", "price": 1150},
            {"label": "1 litre", "price": 2200},
            {"label": "2 litres", "price": 4300},
        ],
    },
    {
        "id": "p7",
        "name": "Indomie Noodles",
        "cat": "Snacks",
        "emoji": "🍜",
        "options": [
            {"label": "Minimie (single)", "price": 150},
            {"label": "Minimie (pack of 10)", "price": 1400},
            {"label": "Superpack (single)", "price": 300},
            {"label": "Superpack (pack of 5)", "price": 1400},
            {"label": "Hungry-man (single)", "price": 500},
            {"label": "Hungry-man (pack of 5)", "price": 2400},
        ],
    },
    {
        "id": "p8",
        "name": "Plantain Chips",
        "cat": "Snacks",
        "emoji": "🍌",
        "options": [
            {"label": "1 single", "price": 300},
            {"label": "3 singles", "price": 850},
            {"label": "6 singles", "price": 1650},
            {"label": "12 singles", "price": 3200},
        ],
    },
    {
        "id": "p9",
        "name": "Chin Chin",
        "cat": "Snacks",
        "emoji": "🍪",
        "options": [
            {"label": "200g", "price": 500},
            {"label": "500g", "price": 1200},
            {"label": "1 kg", "price": 2300},
        ],
    },
    {
        "id": "p10",
        "name": "Meat Pie",
        "cat": "Snacks",
        "emoji": "🥧",
        "options": [
            {"label": "1 single", "price": 500},
            {"label": "4 singles", "price": 1900},
            {"label": "6 singles", "price": 2800},
            {"label": "12 singles", "price": 5500},
        ],
    },
    {
        "id": "p11",
        "name": "Peak Milk",
        "cat": "Drinks & Dairy",
        "emoji": "🥛",
        "options": [
            {"label": "1 sachet", "price": 200},
            {"label": "6 sachets", "price": 1150},
            {"label": "12 sachets", "price": 2200},
            {"label": "24 sachets", "price": 4300},
        ],
    },
    {
        "id": "p12",
        "name": "Bottled Water",
        "cat": "Drinks & Dairy",
        "emoji": "💧",
        "options": [
            {"label": "1 bottle", "price": 150},
            {"label": "6 bottles", "price": 850},
            {"label": "12 bottles", "price": 1600},
            {"label": "24 bottles", "price": 3100},
        ],
    },
    {
        "id": "p13",
        "name": "Coca-Cola",
        "cat": "Drinks & Dairy",
        "emoji": "🥤",
        # All three packaging photographs are the CEO's own: the plastic bottle (its painted
        # checkerboard removed, since a JPEG cannot carry real transparency), the glass bottle and
        # the can. Bottle stays coming soon because no Bottle size is priced.
        "packImages": {
            "Plastic": "/static/products/p13-plastic.webp",
            "Bottle": "/static/products/p13-bottle.webp",
            "Can": "/static/products/p13-can.webp",
        },
        "options": [
            {"label": "1 plastic", "pack": "Plastic", "price": 450},
            {"label": "6 plastics", "pack": "Plastic", "price": 2400},
            {"label": "12 plastics", "pack": "Plastic", "price": 4700},
            {"label": "24 plastics", "pack": "Plastic", "price": 9200},
        ],
    },
    {
        "id": "p14",
        "name": "Fresh Yoghurt",
        "cat": "Drinks & Dairy",
        "emoji": "🧴",
        "options": [
            {"label": "250ml", "price": 700},
            {"label": "500ml", "price": 1300},
            {"label": "1 litre", "price": 2400},
        ],
    },
    {
        "id": "p15",
        "name": "Fresh Tomatoes",
        "cat": "Fresh Produce",
        "emoji": "🍅",
        "options": [
            {"label": "Small basket", "price": 3500},
            {"label": "Medium basket", "price": 6500},
            {"label": "Large basket", "price": 12000},
        ],
    },
    {
        "id": "p16",
        "name": "Onions",
        "cat": "Fresh Produce",
        "emoji": "🧅",
        "options": [
            {"label": "1 kg", "price": 1000},
            {"label": "2 kg", "price": 1900},
            {"label": "5 kg", "price": 4600},
        ],
    },
    {
        "id": "p17",
        "name": "Yam Tubers",
        "cat": "Fresh Produce",
        "emoji": "🍠",
        "options": [
            {"label": "1 tuber", "price": 1600},
            {"label": "2 tubers", "price": 3000},
            {"label": "4 tubers", "price": 5800},
            {"label": "6 tubers", "price": 8500},
        ],
    },
    {
        "id": "p18",
        "name": "Fresh Pepper Mix",
        "cat": "Fresh Produce",
        "emoji": "🌶️",
        "options": [
            {"label": "250g", "price": 600},
            {"label": "500g", "price": 1100},
            {"label": "1 kg", "price": 2100},
        ],
    },
    {
        "id": "p19",
        "name": "Dish Soap",
        "cat": "Household",
        "emoji": "🧴",
        "options": [
            {"label": "250ml", "price": 550},
            {"label": "500ml", "price": 950},
            {"label": "1 litre", "price": 1800},
        ],
    },
    {
        "id": "p20",
        "name": "Toilet Rolls",
        "cat": "Household",
        "emoji": "🧻",
        "options": [
            {"label": "1 roll", "price": 250},
            {"label": "Pack of 4", "price": 950},
            {"label": "Pack of 8", "price": 1750},
            {"label": "Pack of 16", "price": 3300},
        ],
    },
    {
        "id": "p21",
        "name": "Detergent Powder",
        "cat": "Household",
        "emoji": "🧺",
        "options": [
            {"label": "1 sachet", "price": 150},
            {"label": "6 sachets", "price": 850},
            {"label": "12 sachets", "price": 1650},
            {"label": "24 sachets", "price": 3200},
        ],
    },
    {
        "id": "p22",
        "name": "Insecticide Spray",
        "cat": "Household",
        "emoji": "🦟",
        "options": [
            {"label": "300ml", "price": 1400},
            {"label": "600ml", "price": 2600},
            {"label": "1 litre", "price": 4200},
        ],
    },
    {
        "id": "p23",
        "name": "Bread",
        "cat": "Bakery",
        "emoji": "🍞",
        "options": [
            {"label": "Small loaf", "price": 1000},
            {"label": "Medium loaf", "price": 1600},
            {"label": "Large loaf", "price": 2300},
            {"label": "Family loaf", "price": 3000},
        ],
    },
    {
        "id": "p24",
        "name": "Climax Energy Drink",
        "cat": "Drinks & Dairy",
        "emoji": "⚡",
        "options": [
            {"label": "1 bottle", "price": 400},
            {"label": "6 bottles", "price": 2300},
            {"label": "12 bottles", "price": 4500},
            {"label": "24 bottles", "price": 8800},
        ],
    },
    {
        "id": "p25",
        "name": "Pepsi",
        "cat": "Drinks & Dairy",
        "emoji": "🥤",
        "packImages": {
            "Plastic": "/static/products/p25-plastic.webp",
            "Bottle": "/static/products/p25-bottle.webp",
            "Can": "/static/products/p25-can.webp",
        },
        "options": [
            {"label": "1 plastic", "pack": "Plastic", "price": 450},
            {"label": "6 plastics", "pack": "Plastic", "price": 2400},
            {"label": "12 plastics", "pack": "Plastic", "price": 4700},
            {"label": "24 plastics", "pack": "Plastic", "price": 9200},
        ],
    },
    {
        "id": "p26",
        "name": "Amstel Malta",
        "cat": "Drinks & Dairy",
        "emoji": "🍺",
        # The brand is Amstel Malta: the CEO settled it on 17 December. Only Amstel Malta
        # photographs are used, so the Malta Guinness and Maltina pictures are gone for good.
        # The can has its own photograph; no bottle or plastic Amstel Malta photo exists yet, so
        # those two slots stay empty and the product photo shows.
        "packImages": {
            "Plastic": "",
            "Bottle": "",
            "Can": "/static/products/p26-can.webp",
        },
        "options": [
            {"label": "1 bottle", "pack": "Bottle", "price": 500},
            {"label": "6 bottles", "pack": "Bottle", "price": 2800},
            {"label": "12 bottles", "pack": "Bottle", "price": 5500},
            {"label": "24 bottles", "pack": "Bottle", "price": 10800},
        ],
    },
    {
        # Listed, not priced. The CEO confirmed the packaging, and the shop has no price for
        # either drink yet, so both are shown as coming and neither can be ordered.
        "id": "fanta",
        "name": "Fanta",
        "cat": "Drinks & Dairy",
        "emoji": "🍊",
        "packImages": {
            "Plastic": "/static/products/fanta-plastic.webp",
            "Bottle": "/static/products/fanta-bottle.webp",
            "Can": "/static/products/fanta-can.webp",
        },
        "options": [
            {"label": "Plastic", "pack": "Plastic"},
            {"label": "Bottle", "pack": "Bottle"},
            {"label": "Can", "pack": "Can"},
        ],
    },
    {
        "id": "sprite",
        "name": "Sprite",
        "cat": "Drinks & Dairy",
        "emoji": "🥤",
        "packImages": {
            "Plastic": "/static/products/sprite-plastic.webp",
            "Bottle": "/static/products/sprite-bottle.webp",
            "Can": "/static/products/sprite-can.webp",
        },
        "options": [
            {"label": "Plastic", "pack": "Plastic"},
            {"label": "Bottle", "pack": "Bottle"},
            {"label": "Can", "pack": "Can"},
        ],
    },
    {
        # Listed, not priced, packaging not confirmed. The CEO named this drink; no price, size
        # or packaging is confirmed for it, so nothing here claims one.
        "id": "black-bullet",
        "name": "Black Bullet",
        "cat": "Drinks & Dairy",
        "emoji": "🥫",
        "options": [{"label": "Size to be confirmed"}],
    },
    {
        "id": "monster-energy",
        "name": "Monster Energy Drink",
        "cat": "Drinks & Dairy",
        "emoji": "⚡",
        "options": [{"label": "Size to be confirmed"}],
    },
    {
        "id": "hollandia-yoghurt",
        "name": "Hollandia Yoghurt",
        "cat": "Drinks & Dairy",
        "emoji": "🥛",
        "options": [{"label": "Size to be confirmed"}],
    },
    {
        "id": "5-alive",
        "name": "5 Alive",
        "cat": "Drinks & Dairy",
        "emoji": "🍊",
        "options": [{"label": "Size to be confirmed"}],
    },
    {
        "id": "chivita-exotic",
        "name": "Chivita Exotic",
        "cat": "Drinks & Dairy",
        "emoji": "🧃",
        "options": [{"label": "Size to be confirmed"}],
    },
    {
        # No photograph: the only image supplied was a Google Images screenshot, which is not a
        # product photograph. The drawn artwork stands in until a real picture arrives.
        "id": "orijin-bitters",
        "name": "Orijin Bitters",
        "cat": "Drinks & Dairy",
        "emoji": "🍹",
        "options": [{"label": "Size to be confirmed"}],
    },
    {
        # The live shop sells Desperados by the bottle and by the can, and only those two, so it is
        # restored here exactly as it stands in production: same id, same name, same two prices, and
        # no Plastic slot at all. No size, volume, stock or availability is invented.
        "id": "desperado",
        "name": "Desperado",
        "cat": "Drinks & Dairy",
        "emoji": "🍺",
        "packImages": {"Bottle": "", "Can": ""},
        "options": [
            {"label": "Bottle", "pack": "Bottle", "price": 1000},
            {"label": "Can", "pack": "Can", "price": 1000},
        ],
    },
    {
        "id": "p27",
        "name": "Dudu (Milky Drink)",
        "cat": "Drinks & Dairy",
        "emoji": "🥛",
        "options": [
            {"label": "1 bottle", "price": 300},
            {"label": "6 bottles", "price": 1700},
            {"label": "12 bottles", "price": 3300},
            {"label": "24 bottles", "price": 6400},
        ],
    },
    {
        "id": "p28",
        "name": "Perfumes",
        "cat": "Beauty & Personal Care",
        "emoji": "🌸",
        "options": [
            {"label": "Body spray 150ml", "price": 3500},
            {"label": "Body spray 250ml", "price": 5000},
            {"label": "Perfume 50ml", "price": 8000},
            {"label": "Perfume 100ml", "price": 14000},
        ],
    },
]

DELIVERY_FEE = 800


def find_option(product_id, option_index):
    product = next((p for p in PRODUCTS if p["id"] == product_id), None)
    if product is None:
        return None
    if not isinstance(option_index, int) or isinstance(option_index, bool):
        return None
    if option_index < 0 or option_index >= len(product["options"]):
        return None
    return product, product["options"][option_index]
