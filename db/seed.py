"""Fill the KicksLedger database with fake but realistic demo data.

Run after db/001_schema.sql:
    python db/seed.py

Connection string comes from DATABASE_URL (default: dbname=kicksledger).
No real customer data is used anywhere in this file.
"""

import os
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import psycopg
from psycopg import sql
from faker import Faker

DATABASE_URL = os.environ.get("DATABASE_URL", "dbname=kicksledger")

# Override for load tests, e.g. SEED_PAIRS=15000 SEED_SALES=10000
N_PAIRS = int(os.environ.get("SEED_PAIRS", 300))
N_SALES = int(os.environ.get("SEED_SALES", 200))
N_RETURNED = 6
SEED = 42

TODAY = date.today()
FIRST_PURCHASE = TODAY - timedelta(days=365)

# brand -> list of (model name, colorway, typical resale price in USD)
CATALOG = {
    "Nike": [
        ("Kobe 6 Protro", "Grinch", 420),
        ("Kobe 6 Protro", "Mambacita", 380),
        ("Kobe 8 Protro", "Halo", 260),
        ("LeBron 21", "Akoya", 170),
        ("LeBron 21", "Dragon Pearl", 160),
        ("KD 17", "Sunrise", 140),
        ("Sabrina 2", "Conductor", 130),
        ("G.T. Cut 3", "Black Wolf Grey", 180),
        ("Ja 1", "Day One", 120),
    ],
    "Jordan": [
        ("Air Jordan 1 Retro High OG", "Chicago Lost and Found", 330),
        ("Air Jordan 4 Retro", "Bred Reimagined", 260),
        ("Air Jordan 11 Retro", "Gratitude", 280),
        ("Air Jordan 12 Retro", "Flu Game", 240),
        ("Luka 3", "Motorsport", 130),
        ("Tatum 2", "Vortex", 125),
        ("Zion 3", "Gen Zion", 115),
    ],
    "Adidas": [
        ("AE 1", "Velocity Blue", 150),
        ("AE 1", "With Love", 170),
        ("Dame 9", "Bloodline", 100),
        ("Harden Vol. 8", "Core Black", 110),
    ],
    "Puma": [
        ("MB.03", "Toxic", 140),
        ("MB.03", "Lamelo Lo Spark", 125),
        ("Scoot Zeros", "Grey Frost", 95),
    ],
    "New Balance": [
        ("Two WXY v4", "Black White", 110),
        ("Kawhi IV", "Cherry Blossom", 135),
    ],
    "Under Armour": [
        ("Curry 11", "Bruce Lee", 190),
        ("Curry 11", "Dub Nation", 150),
    ],
    "Li-Ning": [
        ("Way of Wade 10", "Lunar New Year", 220),
    ],
    "Anta": [
        ("KAI 1", "Bloodline", 130),
    ],
}

# SKU prefix per brand, used to build made-up SKUs
SKU_PREFIX = {
    "Nike": "NK",
    "Jordan": "JD",
    "Adidas": "AD",
    "Puma": "PM",
    "New Balance": "NB",
    "Under Armour": "UA",
    "Li-Ning": "LN",
    "Anta": "AN",
}

# channel -> (fee rate, charges shipping)
CHANNELS = {
    "StockX": (Decimal("0.09"), True),
    "GOAT": (Decimal("0.095"), True),
    "eBay": (Decimal("0.08"), True),
    "Facebook Marketplace": (Decimal("0.05"), True),
    "Instagram DM": (Decimal("0"), True),
    "In-store": (Decimal("0"), False),
}

# condition -> (weight, multiplier on resale price)
CONDITIONS = {
    "new": (60, Decimal("1.00")),
    "like_new": (25, Decimal("0.85")),
    "used": (15, Decimal("0.65")),
}

SOURCES = ["retail drop", "private seller", "consignment", "online auction", "trade-in"]

# Men's US sizes 7 to 15 in half steps; middle sizes are most common
SIZES = [Decimal(s) / 2 for s in range(14, 31)]
SIZE_WEIGHTS = [max(1, 10 - abs(s - 21)) for s in range(14, 31)]

CENT = Decimal("0.01")


def money(value):
    """Round a Decimal to cents, the way a cash register does."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def insert_returning_id(cur, sql, params):
    """Run an INSERT ... RETURNING <id> and give back the new id."""
    cur.execute(sql, params)
    return cur.fetchone()[0]


def seed_brands_and_models(cur):
    """Insert brands, then their models. Returns a list of (model_id, typical price)."""
    models = []
    for brand, items in CATALOG.items():
        brand_id = insert_returning_id(
            cur,
            "INSERT INTO brands (name) VALUES (%s) RETURNING brand_id",
            (brand,),
        )
        for i, (name, colorway, price) in enumerate(items, start=1):
            sku = f"{SKU_PREFIX[brand]}{random.randint(1000, 9999)}-{i:03d}"
            model_id = insert_returning_id(
                cur,
                """
                INSERT INTO models (brand_id, name, colorway, sku)
                VALUES (%s, %s, %s, %s)
                RETURNING model_id
                """,
                (brand_id, name, colorway, sku),
            )
            models.append((model_id, Decimal(price)))
    return models


def seed_channels(cur):
    """Insert sales channels. Returns {channel_id: (fee rate, charges shipping)}."""
    channels = {}
    for name, info in CHANNELS.items():
        channel_id = insert_returning_id(
            cur,
            "INSERT INTO channels (name) VALUES (%s) RETURNING channel_id",
            (name,),
        )
        channels[channel_id] = info
    return channels


def seed_pairs(cur, fake, models):
    """Insert N_PAIRS pairs. Decide up front which ones get sold or returned."""
    order = list(range(N_PAIRS))
    random.shuffle(order)
    sold_idx = set(order[:N_SALES])
    returned_idx = set(order[N_SALES:N_SALES + N_RETURNED])

    condition_names = list(CONDITIONS)
    condition_weights = [CONDITIONS[c][0] for c in condition_names]

    pairs = []
    for i in range(N_PAIRS):
        model_id, typical_price = random.choice(models)
        condition = random.choices(condition_names, condition_weights)[0]
        size = random.choices(SIZES, SIZE_WEIGHTS)[0]

        # Market value depends on condition; we buy at 55-85% of it
        market_value = typical_price * CONDITIONS[condition][1]
        cost = money(market_value * Decimal(random.uniform(0.55, 0.85)))

        if i in sold_idx:
            # Leave room for a sale date after the purchase date
            purchased_at = fake.date_between(FIRST_PURCHASE, TODAY - timedelta(days=3))
            status = "sold"
        elif i in returned_idx:
            purchased_at = fake.date_between(FIRST_PURCHASE, TODAY)
            status = "returned"
        else:
            purchased_at = fake.date_between(FIRST_PURCHASE, TODAY)
            status = random.choice(["in_stock", "listed", "listed"])

        pair_id = insert_returning_id(
            cur,
            """
            INSERT INTO pairs
                (model_id, size, condition, purchase_price, purchased_at, source, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING pair_id
            """,
            (model_id, size, condition, cost, purchased_at,
             random.choice(SOURCES), status),
        )
        if status == "sold":
            pairs.append((pair_id, cost, market_value, purchased_at))
    return pairs


def seed_sales(cur, sold_pairs, channels):
    """Insert one sale per sold pair, always on or after the purchase date."""
    channel_ids = list(channels)
    for pair_id, cost, market_value, purchased_at in sold_pairs:
        channel_id = random.choice(channel_ids)
        fee_rate, ships = channels[channel_id]

        # Most pairs sell near market value; about 1 in 10 sells at a loss
        if random.random() < 0.1:
            sale_price = money(cost * Decimal(random.uniform(0.80, 0.98)))
        else:
            sale_price = money(market_value * Decimal(random.uniform(0.90, 1.15)))

        fee = money(sale_price * fee_rate)
        shipping = money(Decimal(random.uniform(8, 18))) if ships else Decimal("0.00")

        days_held = (TODAY - purchased_at).days
        sold_at = purchased_at + timedelta(days=random.randint(1, min(days_held, 120)))

        cur.execute(
            """
            INSERT INTO sales (pair_id, channel_id, sale_price, fee, shipping, sold_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (pair_id, channel_id, sale_price, fee, shipping, sold_at),
        )


def main():
    random.seed(SEED)
    Faker.seed(SEED)
    fake = Faker()

    # One transaction: commits on success, rolls back if anything fails
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            # Start clean so the seed can be re-run on its own
            cur.execute(
                "TRUNCATE sales, pairs, models, channels, brands RESTART IDENTITY"
            )
            models = seed_brands_and_models(cur)
            channels = seed_channels(cur)
            sold_pairs = seed_pairs(cur, fake, models)
            seed_sales(cur, sold_pairs, channels)

            for table in ("brands", "models", "channels", "pairs", "sales"):
                # Table names cannot be %s parameters; sql.Identifier quotes them safely
                cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table)))
                print(f"{table:<9} {cur.fetchone()[0]:>4}")


if __name__ == "__main__":
    main()
