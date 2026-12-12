def test_checkout_total_and_conversion(client):
    key = "checkout-flow"
    response = client.post("/api/v1/event",json=dict(type="checkout_start",cart_value=129,session_id=key))
    assert response.json()["features"]["cart_value"] == 129
    score = client.post("/api/v1/evaluate-session",json=dict(session_id=key))
    assert score.status_code == 200
    assert client.post("/api/conversions",json=dict(session_id=key,converted=True)).is_success
    assert client.get("/api/v1/audit-log").json()["sessions"][0]["converted"]


def test_private(client, monkeypatch):
    monkeypatch.setenv("CART_PRIVATE","1")
    assert client.get("/api/analytics").status_code==503
    key="test-"*8
    monkeypatch.setenv("API_KEY",key)
    assert client.get("/health").is_success
    assert client.get("/api/analytics").status_code==401
    assert client.get("/api/analytics",auth=("operator",key)).is_success
    assert client.post("/api/v1/event",json={},auth=("operator",key)).status_code==403
    assert client.post("/api/v1/event",json={"type":"page_view","session_id":"private"},auth=("operator",key),headers={"sec-fetch-site":"same-origin"}).is_success
