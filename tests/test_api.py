"""HTTP API: /pairs and /sales."""

from datetime import date, timedelta

import pytest

NEW_PAIR = {
    "model_id": 1,
    "size": "10.5",
    "condition": "new",
    "purchase_price": "3200000",
    "purchased_at": str(date.today() - timedelta(days=20)),
    "source": "retail drop",
}


def add_pair(client, **overrides):
    response = client.post("/pairs", json={**NEW_PAIR, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def sell(client, pair_id, **overrides):
    body = {"pair_id": pair_id, "channel_id": 1, "sale_price": "4500000",
            "fee": "405000", "shipping": "35000", **overrides}
    return client.post("/sales", json=body)


# GET /pairs ----------------------------------------------------------------


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_list_pairs_returns_names_joined_in(client):
    pairs = client.get("/pairs", params={"limit": 5}).json()
    assert len(pairs) == 5
    assert {"brand", "model", "colorway", "status"} <= pairs[0].keys()


def test_list_pairs_filters_by_status(client):
    pairs = client.get("/pairs", params={"status": "listed", "limit": 500}).json()
    assert pairs
    assert {p["status"] for p in pairs} == {"listed"}


def test_list_pairs_rejects_unknown_status(client):
    assert client.get("/pairs", params={"status": "lost"}).status_code == 422


def test_get_missing_pair_is_404(client):
    assert client.get("/pairs/999999").status_code == 404


# POST /pairs ---------------------------------------------------------------


def test_create_pair(client):
    pair = add_pair(client)
    assert pair["status"] == "in_stock"
    assert float(pair["purchase_price"]) == 3_200_000
    assert client.get(f"/pairs/{pair['pair_id']}").json() == pair


def test_create_pair_validates_body(client):
    bad = [
        {"purchase_price": "-1"},
        {"size": "10.3"},
        {"condition": "destroyed"},
        {"status": "sold"},
        {"unexpected": "field"},
    ]
    for override in bad:
        response = client.post("/pairs", json={**NEW_PAIR, **override})
        assert response.status_code == 422, override


def test_create_pair_with_unknown_model_is_422(client):
    response = client.post("/pairs", json={**NEW_PAIR, "model_id": 999999})
    assert response.status_code == 422
    assert "foreign key" in response.json()["detail"]


# PATCH /pairs/{id} ----------------------------------------------------------


def test_patch_changes_only_the_fields_sent(client):
    pair = add_pair(client)
    response = client.patch(f"/pairs/{pair['pair_id']}", json={"status": "listed"})
    assert response.status_code == 200
    updated = response.json()
    assert updated["status"] == "listed"
    assert updated["purchase_price"] == pair["purchase_price"]
    assert updated["source"] == pair["source"]


def test_patch_cannot_mark_a_pair_sold(client):
    pair = add_pair(client)
    response = client.patch(f"/pairs/{pair['pair_id']}", json={"status": "sold"})
    assert response.status_code == 422


def test_patch_cannot_change_status_of_a_sold_pair(client):
    pair = add_pair(client)
    assert sell(client, pair["pair_id"]).status_code == 201
    response = client.patch(f"/pairs/{pair['pair_id']}", json={"status": "in_stock"})
    assert response.status_code == 409


def test_patch_null_for_required_field_is_422(client):
    pair = add_pair(client)
    response = client.patch(f"/pairs/{pair['pair_id']}", json={"size": None})
    assert response.status_code == 422


def test_patch_missing_pair_is_404(client):
    assert client.patch("/pairs/999999", json={"status": "listed"}).status_code == 404


def test_column_names_in_patch_cannot_be_injected(client):
    pair = add_pair(client)
    response = client.patch(
        f"/pairs/{pair['pair_id']}", json={"status = 'sold' --": "x"}
    )
    assert response.status_code == 422
    assert client.get(f"/pairs/{pair['pair_id']}").json()["status"] == "in_stock"


# POST /sales ---------------------------------------------------------------


def test_sell_a_pair(client):
    pair = add_pair(client)
    response = sell(client, pair["pair_id"])
    assert response.status_code == 201
    sale = response.json()
    # 4,500,000 - 405,000 - 35,000 - 3,200,000
    assert float(sale["profit"]) == 860_000
    assert sale["sold_at"] == str(date.today())
    assert client.get(f"/pairs/{pair['pair_id']}").json()["status"] == "sold"


def test_selling_twice_is_409(client):
    pair = add_pair(client)
    assert sell(client, pair["pair_id"]).status_code == 201
    response = sell(client, pair["pair_id"])
    assert response.status_code == 409
    assert "cannot be sold" in response.json()["detail"]


def test_selling_a_returned_pair_is_409(client):
    pair = add_pair(client)
    client.patch(f"/pairs/{pair['pair_id']}", json={"status": "returned"})
    assert sell(client, pair["pair_id"]).status_code == 409


def test_selling_a_missing_pair_is_404(client):
    assert sell(client, 999999).status_code == 404


def test_sale_before_purchase_date_is_422(client):
    pair = add_pair(client)
    response = sell(client, pair["pair_id"], sold_at=str(date.today() - timedelta(days=60)))
    assert response.status_code == 422
    assert client.get(f"/pairs/{pair['pair_id']}").json()["status"] == "in_stock"


def test_sale_with_unknown_channel_is_422(client):
    pair = add_pair(client)
    assert sell(client, pair["pair_id"], channel_id=999).status_code == 422


def test_sale_with_negative_price_is_422(client):
    pair = add_pair(client)
    assert sell(client, pair["pair_id"], sale_price="-10").status_code == 422


def test_sql_in_a_value_is_stored_as_plain_text(client):
    evil = "x'); DROP TABLE sales; --"
    pair = add_pair(client, source=evil)
    assert pair["source"] == evil
    assert client.get("/pairs", params={"limit": 1}).status_code == 200
    assert sell(client, pair["pair_id"]).status_code == 201


# Catalog and counts ----------------------------------------------------------


def test_list_models(client):
    models = client.get("/models").json()
    assert len(models) == 29
    assert {"model_id", "brand", "name", "colorway", "sku"} == models[0].keys()


def test_list_channels(client):
    names = [c["name"] for c in client.get("/channels").json()]
    assert "Shopee" in names


def test_summary_counts_match_the_list(client):
    summary = client.get("/pairs/summary").json()
    counts = summary["counts"]
    assert set(counts) == {"in_stock", "listed", "sold", "returned"}
    returned = client.get("/pairs", params={"status": "returned", "limit": 500}).json()
    assert counts["returned"] == len(returned)
    assert float(summary["stock_value"]) > 0


def test_search_by_model_name_or_sku(client):
    pairs = client.get("/pairs", params={"q": "kobe", "limit": 500}).json()
    assert pairs
    assert all("Kobe" in p["model"] for p in pairs)
    sku = pairs[0]["sku"]
    by_sku = client.get("/pairs", params={"q": sku.lower(), "limit": 500}).json()
    assert {p["sku"] for p in by_sku} == {sku}


def test_search_wildcards_are_literal(client):
    assert client.get("/pairs", params={"q": "%"}).json() == []
    assert client.get("/pairs", params={"q": "_"}).json() == []


# Front end -------------------------------------------------------------------


def test_inventory_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Kho hàng" in response.text
    assert client.get("/js/inventory.js").status_code == 200


def test_api_routes_still_win_over_static_files(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == 200


# Dashboard -------------------------------------------------------------------


def test_monthly_has_twelve_months_in_order(client):
    months = client.get("/dashboard/monthly").json()
    assert len(months) == 12
    assert [m["month"] for m in months] == sorted(m["month"] for m in months)
    assert months[-1]["month"] == date.today().replace(day=1).isoformat()


def test_monthly_profit_matches_the_sales(client, admin):
    total = admin.execute(
        """
        SELECT coalesce(sum(profit), 0) FROM v_pair_profit
        WHERE sold_at >= date_trunc('month', CURRENT_DATE) - interval '11 months'
        """
    ).fetchone()[0]
    months = client.get("/dashboard/monthly").json()
    assert sum(float(m["profit"]) for m in months) == pytest.approx(float(total))


def test_monthly_periods(client, admin):
    assert len(client.get("/dashboard/monthly", params={"months": 3}).json()) == 3
    every_month = client.get("/dashboard/monthly", params={"months": 0}).json()
    first_sale = admin.execute("SELECT min(month) FROM v_monthly_summary").fetchone()[0]
    assert every_month[0]["month"] == first_sale.isoformat()
    assert client.get("/dashboard/monthly", params={"months": -1}).status_code == 422


def test_brands_are_grouped_into_at_most_six_bars(client, admin):
    rows = client.get("/dashboard/brands", params={"months": 0}).json()
    assert len(rows) <= 6
    total = admin.execute("SELECT sum(profit) FROM v_pair_profit").fetchone()[0]
    assert sum(float(r["profit"]) for r in rows) == pytest.approx(float(total))


def test_inventory_age_buckets(client, admin):
    rows = client.get("/dashboard/inventory-age").json()
    assert [r["bucket"] for r in rows] == ["0-30", "31-60", "61-90", "90+"]
    owned = admin.execute("SELECT count(*) FROM v_inventory_age").fetchone()[0]
    assert sum(r["pairs"] for r in rows) == owned


def test_older_than_matches_the_oldest_bucket(client):
    oldest = client.get("/dashboard/inventory-age").json()[-1]["pairs"]
    pairs = client.get("/pairs", params={"older_than": 90, "limit": 500}).json()
    assert len(pairs) == oldest
    assert {p["status"] for p in pairs} <= {"in_stock", "listed"}
