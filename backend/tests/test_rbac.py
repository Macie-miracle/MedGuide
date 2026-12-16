from sqlalchemy import select

from app.models import AuditEvent
from app.models.enums import Role
from tests.conftest import login, make_user


def test_anonymous_cannot_list_users(client):
    assert client.get("/api/v1/users").status_code == 401


def test_non_admin_roles_cannot_list_users(client):
    for i, role in enumerate([Role.public, Role.professional, Role.pharmacist_reviewer]):
        make_user(f"u{i}@example.com", role)
        headers = login(client, f"u{i}@example.com")
        assert client.get("/api/v1/users", headers=headers).status_code == 403


def test_admin_promotes_user_and_change_is_audited(client, db):
    make_user("admin@example.com", Role.admin)
    target = make_user("pharm@example.com", Role.public)
    admin_h = login(client, "admin@example.com")

    r = client.patch(
        f"/api/v1/users/{target.id}/role",
        json={"role": "pharmacist_reviewer", "professional_verified": True},
        headers=admin_h,
    )
    assert r.status_code == 200
    assert r.json()["role"] == "pharmacist_reviewer"

    event = db.scalar(select(AuditEvent).where(AuditEvent.action == "user.set_role"))
    assert event is not None
    assert event.entity_id == target.id
    assert event.input_ref == {"role": "public", "professional_verified": False}
    assert event.output["role"] == "pharmacist_reviewer"

    # The promoted user (new login) may now use Professional mode.
    user_h = login(client, "pharm@example.com")
    r = client.patch("/api/v1/me", json={"default_mode": "professional"}, headers=user_h)
    assert r.status_code == 200


def test_demotion_to_public_resets_mode(client):
    make_user("admin@example.com", Role.admin)
    target = make_user("pro@example.com", Role.professional)
    pro_h = login(client, "pro@example.com")
    client.patch("/api/v1/me", json={"default_mode": "professional"}, headers=pro_h)

    r = client.patch(
        f"/api/v1/users/{target.id}/role",
        json={"role": "public"},
        headers=login(client, "admin@example.com"),
    )
    assert r.json()["default_mode"] == "public"


def test_set_role_unknown_user_404(client):
    make_user("admin@example.com", Role.admin)
    r = client.patch(
        "/api/v1/users/00000000-0000-0000-0000-000000000000/role",
        json={"role": "admin"},
        headers=login(client, "admin@example.com"),
    )
    assert r.status_code == 404


def test_deactivated_user_token_rejected(client, db):
    from app.models import AppUser

    user = make_user("gone@example.com", Role.professional)
    headers = login(client, "gone@example.com")
    row = db.get(AppUser, user.id)
    row.is_active = False
    db.commit()
    assert client.get("/api/v1/me", headers=headers).status_code == 401
