"""HTTP API: /pairs and /sales."""

from datetime import date, timedelta

NEW_PAIR = {
    "model_id": 1,
    "size": "10.5",
    "condition": "new",
    "purchase_price": "120.00",
    "purchased_at": str(date.today() - timedelta(days=20)),
    "source": "retail drop",
}


def add_pair(client, **overrides):
    response = client.post("/pairs", json={**NEW_PAIR, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def sell(client, pair_id, **overrides):
    body = {"pair_id": pair_id, "channel_id": 1, "sale_price": "180.00",
            "fee": "16.20", "shipping": "12.00", **overrides}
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
    assert pair["purchase_price"] == "120.00"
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
    # 180.00 - 16.20 - 12.00 - 120.00
    assert sale["profit"] == "31.80"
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
