import pytest

from app.core.db import SessionLocal
from app.seed import load as seed


@pytest.fixture(autouse=True)
def seeded():
    with SessionLocal() as db:
        seed.run(db, publish=True)
        db.commit()


def test_disease_search(client):
    names = [d["name"] for d in client.get("/api/v1/diseases", params={"q": "diab"}).json()]
    assert names == ["Type 2 diabetes mellitus"]
    by_code = client.get("/api/v1/diseases", params={"q": "BA00"}).json()
    assert by_code[0]["icd11_code"] == "BA00"


def test_disease_page_flows_overview_to_goals_to_classes(client):
    d = client.get("/api/v1/diseases", params={"q": "BA00"}).json()[0]
    body = client.get(f"/api/v1/diseases/{d['id']}").json()
    assert body["overview"]
    goals = [g["goal"] for g in body["treatment_options"]]
    assert goals == ["control"]
    for opt in body["treatment_options"][0]["options"]:
        assert opt["source_id"] in {s["id"] for s in body["sources"]}
    classes = {c["atc_code"]: c for c in body["medicine_classes"]}
    assert "amlodipine" in {m["generic_name"] for m in classes["C08CA"]["medicines"]}
    assert body["patient_guides"][0]["patient_type"] == "elderly"
    assert body["disclaimer"]


def test_goal_order_is_fixed(client):
    d = client.get("/api/v1/diseases", params={"q": "2C6Z"}).json()[0]
    goals = [
        g["goal"] for g in client.get(f"/api/v1/diseases/{d['id']}").json()["treatment_options"]
    ]
    assert goals == ["cure", "palliate"]


def test_treatment_methods_cover_all_categories(client):
    cats = {m["category"] for m in client.get("/api/v1/treatment-methods").json()}
    assert len(cats) == 12


def test_patient_guides_cover_all_types_and_cite(client):
    guides = client.get("/api/v1/patient-guides").json()
    assert len({g["patient_type"] for g in guides}) == 12
    assert all(g["source"]["url"].startswith("https://") and g["verified_on"] for g in guides)
    one = client.get("/api/v1/patient-guides", params={"type": "renal"}).json()
    assert len(one) == 1 and "eGFR" in one[0]["body"]


def test_reference_topics_cover_six_sciences(client):
    topics = client.get("/api/v1/reference-topics").json()
    assert len({t["science"] for t in topics}) == 6


def test_unknown_disease_404(client):
    r = client.get("/api/v1/diseases/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404
