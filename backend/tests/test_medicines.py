import pytest
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models import AtcCode, AuditEvent, Medicine, MedicineAtc, MedicineVersion, ReviewTask
from app.models.enums import RecordStatus, Role
from app.seed import load as seed
from tests.conftest import login, make_user


@pytest.fixture
def seeded():
    with SessionLocal() as db:
        seed.run(db, publish=True)
        db.commit()


@pytest.fixture
def seeded_drafts():
    with SessionLocal() as db:
        seed.run(db, publish=False)
        db.commit()


def med_id(name: str) -> str:
    with SessionLocal() as db:
        return str(db.scalar(select(Medicine.id).where(Medicine.generic_name == name)))


# ---------------------------------------------------------------- seed coverage
def test_seed_covers_all_14_groups_with_at_least_5(seeded):
    with SessionLocal() as db:
        groups = db.scalars(select(AtcCode.code).where(AtcCode.level == 1)).all()
        assert len(groups) == 14
        for g in groups:
            n = db.scalar(
                select(func.count(func.distinct(MedicineAtc.medicine_id))).where(
                    MedicineAtc.atc_code.startswith(g)
                )
            )
            assert n >= 5, f"ATC group {g} has {n} medicines"


def test_seed_atc_paths_are_complete(seeded):
    with SessionLocal() as db:
        for code in db.scalars(select(MedicineAtc.atc_code)).all():
            node, depth = db.get(AtcCode, code), 5
            while node.parent_code:
                node, depth = db.get(AtcCode, node.parent_code), depth - 1
                assert node.level == depth
            assert node.level == 1


def test_seed_is_idempotent(seeded):
    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(Medicine))
        stats = seed.run(db, publish=True)
        db.commit()
    assert stats["medicines"] == 0
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Medicine)) == before


def test_default_seed_is_draft_with_review_tasks(seeded_drafts, client):
    with SessionLocal() as db:
        statuses = set(db.scalars(select(Medicine.status)).all())
        tasks = db.scalar(select(func.count()).select_from(ReviewTask))
        meds = db.scalar(select(func.count()).select_from(Medicine))
    assert statuses == {RecordStatus.draft}
    assert tasks == meds
    # Drafts are invisible to the public.
    assert client.get("/api/v1/medicines").json()["total"] == 0


# ---------------------------------------------------------------- browsing
def test_list_and_search(seeded, client):
    r = client.get("/api/v1/medicines", params={"q": "metf"}).json()
    assert [m["generic_name"] for m in r["items"]] == ["metformin"]
    assert r["disclaimer"].startswith("Information only")
    # brand search
    r = client.get("/api/v1/medicines", params={"q": "panadol"}).json()
    assert [m["generic_name"] for m in r["items"]] == ["paracetamol"]


def test_filters(seeded, client):
    def names(**params):
        r = client.get("/api/v1/medicines", params={"size": 100, **params}).json()
        return {m["generic_name"] for m in r["items"]}

    assert {"atorvastatin", "simvastatin"} <= names(atc="C10")
    assert names(atc="C10AA05") == {"atorvastatin"}
    assert "insulin glargine" in names(technology_type="biologic")
    assert names(technology_type="cell_gene") == {"tisagenlecleucel"}
    assert "salbutamol" in names(form="inhaler")
    assert all(n in names(route="ophthalmic") for n in ["timolol", "latanoprost"])
    assert "morphine" in names(legal_status="controlled")
    assert "metformin" in names(disease="5A11")
    assert all(n.startswith("a") for n in names(letter="a"))


def test_detail_has_sources_and_verified_dates(seeded, client):
    body = client.get(f"/api/v1/medicines/{med_id('metformin')}").json()
    assert body["atc"][0]["code"] == "A10BA02"
    assert [p["code"] for p in body["atc"][0]["path"]] == ["A", "A10", "A10B", "A10BA", "A10BA02"]
    source_ids = {s["id"] for s in body["sources"]}
    assert source_ids
    all_items = [i for items in body["statements"].values() for i in items]
    all_items += [i for items in body["special_populations"].values() for i in items]
    all_items += body["indications"]
    assert all_items
    for item in all_items:
        assert item["source_id"] in source_ids
        assert item["verified_on"]
    assert "renal" in body["special_populations"]
    assert body["disclaimer"]


def test_two_atc_codes_for_one_medicine(seeded, client):
    body = client.get(f"/api/v1/medicines/{med_id('ciprofloxacin')}").json()
    assert {a["code"] for a in body["atc"]} == {"J01MA02", "S02AA15"}


def test_public_mode_hides_management_and_dosing(seeded, client):
    body = client.get(f"/api/v1/medicines/{med_id('warfarin')}").json()
    assert body["mode"] == "public"
    assert "dosing_note" not in body["statements"]
    assert body["interactions"] and all("management" not in i for i in body["interactions"])
    assert body["public_note"]


def test_public_user_cannot_force_professional_mode(seeded, client):
    make_user("p@example.com", Role.public)
    body = client.get(
        f"/api/v1/medicines/{med_id('warfarin')}",
        params={"mode": "professional"},
        headers=login(client, "p@example.com"),
    ).json()
    assert body["mode"] == "public"


def test_professional_mode_shows_management(seeded, client):
    make_user("pro@example.com", Role.professional)
    body = client.get(
        f"/api/v1/medicines/{med_id('warfarin')}",
        params={"mode": "professional"},
        headers=login(client, "pro@example.com"),
    ).json()
    assert body["mode"] == "professional"
    assert all(i["management"] for i in body["interactions"])


def test_khmer_falls_back_to_english(seeded, client):
    body = client.get(
        f"/api/v1/medicines/{med_id('metformin')}", headers={"Accept-Language": "km-KH"}
    ).json()
    assert body["mechanism_of_action"].startswith("Lowers hepatic glucose")


def test_unknown_medicine_404(client):
    assert client.get("/api/v1/medicines/00000000-0000-0000-0000-000000000000").status_code == 404


# ---------------------------------------------------------------- ATC browser
def test_atc_browser(seeded, client):
    groups = client.get("/api/v1/atc").json()
    assert [g["code"] for g in groups] == list("ABCDGHJLMNPRSV")
    assert all(g["medicine_count"] >= 5 for g in groups)
    node = client.get("/api/v1/atc/a10").json()
    assert node["name"] == "Drugs used in diabetes"
    assert {c["code"] for c in node["children"]} == {"A10A", "A10B"}
    meds = client.get("/api/v1/atc/A10/medicines").json()
    assert {m["generic_name"] for m in meds["items"]} == {
        "metformin",
        "gliclazide",
        "insulin glargine",
    }
    assert client.get("/api/v1/atc/ZZ").status_code == 404


# ---------------------------------------------------------------- interactions
def test_interaction_check_needs_professional(seeded, client):
    ids = [med_id("warfarin"), med_id("fluconazole")]
    assert client.post("/api/v1/interactions/check", json={"medicine_ids": ids}).status_code == 401


def test_interaction_check_finds_and_orders_by_severity(seeded, client):
    make_user("pro@example.com", Role.professional)
    ids = [med_id(n) for n in ["warfarin", "fluconazole", "sildenafil", "glyceryl trinitrate"]]
    r = client.post(
        "/api/v1/interactions/check",
        json={"medicine_ids": ids},
        headers=login(client, "pro@example.com"),
    ).json()
    assert r["pairs_checked"] == 6
    sev = [i["severity"] for i in r["interactions"]]
    assert sev == ["contraindicated", "major"]
    assert all(i["source"]["url"].startswith("https://") for i in r["interactions"])


# ---------------------------------------------------------------- versions and review
def _payload_from_detail(client, headers, name):
    v = client.get(f"/api/v1/medicines/{med_id(name)}/versions/1", headers=headers).json()
    return v["snapshot"]


def test_change_goes_through_review_and_creates_version(seeded, client):
    make_user("rev1@example.com", Role.pharmacist_reviewer)
    make_user("rev2@example.com", Role.pharmacist_reviewer)
    h1, h2 = login(client, "rev1@example.com"), login(client, "rev2@example.com")
    mid = med_id("metformin")

    record = _payload_from_detail(client, h1, "metformin")
    record["drug_class"] = "Biguanide antidiabetic"
    record["change_note"] = "Clarify class name"
    r = client.put(f"/api/v1/medicines/{mid}", json=record, headers=h1)
    assert r.status_code == 202, r.text
    assert r.json()["changed_fields"] == ["drug_class"]
    task_id = r.json()["review_task_id"]

    # Live record unchanged until approval.
    assert client.get(f"/api/v1/medicines/{mid}").json()["drug_class"] == "Biguanide"

    # Proposer cannot approve their own change.
    r = client.post(f"/api/v1/review/tasks/{task_id}/approve", json={}, headers=h1)
    assert r.status_code == 403

    queue = client.get("/api/v1/review/tasks", headers=h2).json()
    assert [t["id"] for t in queue] == [task_id]
    detail = client.get(f"/api/v1/review/tasks/{task_id}", headers=h2).json()
    assert detail["diff"]["drug_class"] == {
        "before": "Biguanide",
        "after": "Biguanide antidiabetic",
    }

    r = client.post(f"/api/v1/review/tasks/{task_id}/approve", json={"note": "ok"}, headers=h2)
    assert r.json() == {"status": "approved", "version_no": 2}
    assert client.get(f"/api/v1/medicines/{mid}").json()["drug_class"] == "Biguanide antidiabetic"

    versions = client.get(f"/api/v1/medicines/{mid}/versions", headers=h1).json()
    assert [v["version_no"] for v in versions] == [2, 1]
    assert versions[0]["changed_fields"] == ["drug_class"]

    # Deciding twice is refused.
    again = client.post(f"/api/v1/review/tasks/{task_id}/approve", json={}, headers=h2)
    assert again.status_code == 409

    with SessionLocal() as db:
        actions = set(db.scalars(select(AuditEvent.action)).all())
    assert {"medicine.propose_update", "review.approve"} <= actions


def test_reject_needs_reason_and_keeps_record(seeded, client):
    make_user("rev1@example.com", Role.pharmacist_reviewer)
    make_user("rev2@example.com", Role.pharmacist_reviewer)
    h1, h2 = login(client, "rev1@example.com"), login(client, "rev2@example.com")
    mid = med_id("amlodipine")
    record = _payload_from_detail(client, h1, "amlodipine")
    record["who_essential"] = False
    task_id = client.put(f"/api/v1/medicines/{mid}", json=record, headers=h1).json()[
        "review_task_id"
    ]
    assert (
        client.post(f"/api/v1/review/tasks/{task_id}/reject", json={}, headers=h2).status_code
        == 422
    )
    r = client.post(
        f"/api/v1/review/tasks/{task_id}/reject", json={"note": "Still on the 2023 EML"}, headers=h2
    )
    assert r.json()["status"] == "rejected"
    assert client.get(f"/api/v1/medicines/{mid}").json()["who_essential"] is True


def test_new_medicine_requires_cited_statements(seeded, client):
    make_user("rev1@example.com", Role.pharmacist_reviewer)
    make_user("rev2@example.com", Role.pharmacist_reviewer)
    h1, h2 = login(client, "rev1@example.com"), login(client, "rev2@example.com")
    ref_id = client.get(f"/api/v1/medicines/{med_id('metformin')}").json()["sources"][0]["id"]
    payload = {
        "generic_name": "Empagliflozin",
        "technology_type": "small_molecule",
        "legal_status": "rx",
        "atc_codes": ["A10BA02"],
        "statements": [
            {"kind": "side_effect", "text": {"en": "Genital fungal infections."}}  # no source
        ],
    }
    assert client.post("/api/v1/medicines", json=payload, headers=h1).status_code == 422

    payload["statements"][0] |= {"reference_id": ref_id, "verified_on": "2026-12-16"}
    payload["atc_codes"] = ["A10"]  # not level 5
    assert client.post("/api/v1/medicines", json=payload, headers=h1).status_code == 422

    payload["atc_codes"] = ["A10BA02"]
    r = client.post("/api/v1/medicines", json=payload, headers=h1)
    assert r.status_code == 202
    new_id, task_id = r.json()["medicine_id"], r.json()["review_task_id"]
    assert client.get(f"/api/v1/medicines/{new_id}").status_code == 404  # not yet live
    client.post(f"/api/v1/review/tasks/{task_id}/approve", json={}, headers=h2)
    body = client.get(f"/api/v1/medicines/{new_id}").json()
    assert body["generic_name"] == "empagliflozin"
    assert body["version"] == 1


def test_non_reviewer_cannot_propose(seeded, client):
    make_user("pro@example.com", Role.professional)
    r = client.post(
        "/api/v1/medicines",
        json={"generic_name": "x1", "technology_type": "small_molecule", "legal_status": "rx"},
        headers=login(client, "pro@example.com"),
    )
    assert r.status_code == 403


def test_approving_seed_task_publishes(seeded_drafts, client):
    make_user("rev@example.com", Role.pharmacist_reviewer)
    h = login(client, "rev@example.com")
    mid = med_id("paracetamol")
    with SessionLocal() as db:
        task_id = db.scalar(select(ReviewTask.id).where(ReviewTask.entity_id == mid))
    r = client.post(f"/api/v1/review/tasks/{task_id}/approve", json={}, headers=h)
    assert r.json()["version_no"] == 2
    assert client.get(f"/api/v1/medicines/{mid}").status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(MedicineVersion)) >= 2
