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

# brand -> list of (model name, colorway, typical resale price in VND)
CATALOG = {
    "Nike": [
        ("Kobe 6 Protro", "Grinch", 10_500_000),
        ("Kobe 6 Protro", "Mambacita", 9_500_000),
        ("Kobe 8 Protro", "Halo", 6_500_000),
        ("LeBron 21", "Akoya", 4_250_000),
        ("LeBron 21", "Dragon Pearl", 4_000_000),
        ("KD 17", "Sunrise", 3_500_000),
        ("Sabrina 2", "Conductor", 3_250_000),
        ("G.T. Cut 3", "Black Wolf Grey", 4_500_000),
        ("Ja 1", "Day One", 3_000_000),
    ],
    "Jordan": [
        ("Air Jordan 1 Retro High OG", "Chicago Lost and Found", 8_250_000),
        ("Air Jordan 4 Retro", "Bred Reimagined", 6_500_000),
        ("Air Jordan 11 Retro", "Gratitude", 7_000_000),
        ("Air Jordan 12 Retro", "Flu Game", 6_000_000),
        ("Luka 3", "Motorsport", 3_250_000),
        ("Tatum 2", "Vortex", 3_125_000),
        ("Zion 3", "Gen Zion", 2_875_000),
    ],
    "Adidas": [
        ("AE 1", "Velocity Blue", 3_750_000),
        ("AE 1", "With Love", 4_250_000),
        ("Dame 9", "Bloodline", 2_500_000),
        ("Harden Vol. 8", "Core Black", 2_750_000),
    ],
    "Puma": [
        ("MB.03", "Toxic", 3_500_000),
        ("MB.03", "Lamelo Lo Spark", 3_125_000),
        ("Scoot Zeros", "Grey Frost", 2_375_000),
    ],
    "New Balance": [
        ("Two WXY v4", "Black White", 2_750_000),
        ("Kawhi IV", "Cherry Blossom", 3_375_000),
    ],
    "Under Armour": [
        ("Curry 11", "Bruce Lee", 4_750_000),
        ("Curry 11", "Dub Nation", 3_750_000),
    ],
    "Li-Ning": [
        ("Way of Wade 10", "Lunar New Year", 5_500_000),
    ],
    "Anta": [
        ("KAI 1", "Bloodline", 3_250_000),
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

# channel -> (fee rate, shop pays shipping). Made-up demo rates, not any platform's real fees.
CHANNELS = {
    "Facebook": (Decimal("0"), True),
    "Shopee": (Decimal("0.09"), True),
    "TikTok Shop": (Decimal("0.08"), True),
    "Instagram": (Decimal("0"), True),
    "Bán trực tiếp": (Decimal("0"), False),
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

# Vietnamese prices are quoted in whole thousands of dong
THOUSAND = Decimal("1000")


def money(value):
    """Round a Decimal amount of dong to the nearest 1,000."""
    return (value / THOUSAND).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * THOUSAND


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
        shipping = money(Decimal(random.uniform(20_000, 45_000))) if ships else Decimal("0")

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
