def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_ready_checks_database(client):
    assert client.get("/api/v1/ready").json() == {"status": "ready"}


def test_meta_has_cambodia_settings_and_bilingual_disclaimer(client):
    body = client.get("/api/v1/meta").json()
    assert body["country"] == "KH"
    assert body["timezone"] == "Asia/Phnom_Penh"
    assert body["emergency_number"] == "119"
    assert set(body["locales"]) == {"en", "km"}
    assert body["disclaimer"]["en"].startswith("Information only, not medical advice")
    assert body["disclaimer"]["km"]
