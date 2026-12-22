"""Tests for admin authorization, dashboard stats, users, FAQs, health info, sources, and languages."""

from __future__ import annotations


def test_admin_endpoints_enforce_role(client, user_headers):
    for endpoint in (
        "/api/admin/dashboard",
        "/api/admin/stats",
        "/api/admin/statistics",
        "/api/admin/analytics",
        "/api/admin/disease-statistics",
        "/api/admin/chat-statistics",
        "/api/admin/ai-performance",
        "/api/admin/feedback",
        "/api/admin/audit-logs",
        "/api/admin/moderation/conversations",
        "/api/admin/users",
        "/api/admin/diseases",
        "/api/admin/faqs",
        "/api/admin/health-info",
        "/api/admin/sources",
        "/api/admin/languages",
    ):
        assert client.get(endpoint).status_code == 401
        assert client.get(endpoint, headers=user_headers).status_code == 403


def test_admin_dashboard_stats_and_users(client, admin_headers):
    dash = client.get("/api/admin/dashboard", headers=admin_headers)
    assert dash.status_code == 200
    assert dash.get_json()["stats"]["total_diseases"] == 10

    # Frontend admin.js calls /api/admin/stats
    stats = client.get("/api/admin/stats", headers=admin_headers)
    assert stats.status_code == 200
    sd = stats.get_json()
    assert sd["total_diseases"] == 10
    assert sd["total_users"] == 2
    assert sd["total_admins"] == 1
    assert sd["total_faqs"] >= 9

    # Users list never exposes password hashes
    users = client.get("/api/admin/users", headers=admin_headers)
    assert users.status_code == 200
    for u in users.get_json()["users"]:
        assert "password_hash" not in u
        assert "password" not in u


def test_admin_crud_sources_faqs_health_info_and_languages(client, admin_headers):
    # Source rejects javascript: URLs (XSS prevention)
    bad_src = client.post(
        "/api/admin/sources",
        headers=admin_headers,
        json={"name": "Bad Source", "url": "javascript:alert(1)"},
    )
    assert bad_src.status_code == 400

    src = client.post(
        "/api/admin/sources",
        headers=admin_headers,
        json={"name": "ICMR India", "url": "https://www.icmr.gov.in/", "description": "Indian Council of Medical Research"},
    )
    assert src.status_code == 201
    src_id = src.get_json()["source"]["id"]
    assert client.put(f"/api/admin/sources/{src_id}", headers=admin_headers, json={"description": "Updated ICMR"}).status_code == 200
    assert client.delete(f"/api/admin/sources/{src_id}", headers=admin_headers).status_code == 200

    # FAQs CRUD
    faq = client.post(
        "/api/admin/faqs",
        headers=admin_headers,
        json={"question": "Is ORS safe for mild dehydration?", "answer": "Yes, ORS helps restore fluids and salts.", "language": "en"},
    )
    assert faq.status_code == 201
    faq_id = faq.get_json()["faq"]["id"]
    assert client.put(f"/api/admin/faqs/{faq_id}", headers=admin_headers, json={"answer": "Updated ORS answer."}).status_code == 200
    assert client.delete(f"/api/admin/faqs/{faq_id}", headers=admin_headers).status_code == 200

    # Health info CRUD (used by frontend admin.js)
    info = client.post(
        "/api/admin/health-info",
        headers=admin_headers,
        json={"title": "Heatwave Safety", "category": "Prevention", "content": "Stay hydrated and avoid peak afternoon sun."},
    )
    assert info.status_code == 201
    info_id = info.get_json()["item"]["id"]
    assert client.put(f"/api/admin/health-info/{info_id}", headers=admin_headers, json={"title": "Summer Heatwave Safety"}).status_code == 200
    assert client.delete(f"/api/admin/health-info/{info_id}", headers=admin_headers).status_code == 200

    # Languages CRUD (mr & bn are now pre-seeded, so test adding Gujarati)
    lang = client.post(
        "/api/admin/languages",
        headers=admin_headers,
        json={"code": "gu", "name": "Gujarati", "enabled": True},
    )
    assert lang.status_code == 201
    lang_id = lang.get_json()["language"]["id"]
    assert client.put(f"/api/admin/languages/{lang_id}", headers=admin_headers, json={"enabled": False}).status_code == 200
    assert client.delete(f"/api/admin/languages/{lang_id}", headers=admin_headers).status_code == 200
