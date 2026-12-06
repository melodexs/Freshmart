"""The show/hide control is on every password field, and the fields start masked."""

from __future__ import annotations

import re

SIGNUP = {
    "name": "Ada Obi",
    "phone": "08011111111",
    "email": "ada@example.com",
    "password": "secret123",
    "passwordConfirm": "secret123",
}


def password_inputs(html: str) -> list[str]:
    return re.findall(r"<input[^>]*type=\"password\"[^>]*>", html)


def test_the_script_is_served_and_does_both_directions(client):
    r = client.get("/static/js/password-toggle.js")
    assert r.status_code == 200
    body = r.text
    assert 'input.type = showing ? "text" : "password"' in body
    assert "Show password" in body and "Hide password" in body
    assert 'button.type = "button"' in body, "the control must never submit the form"


def test_customer_sign_in_and_sign_up_load_the_control(client):
    home = client.get("/").text
    assert "/static/js/password-toggle.js" in home
    for path in ("/ui/signin", "/ui/signup"):
        r = client.get(path)
        assert r.status_code == 200
        html = r.text
        assert password_inputs(html), f"{path} has no password field"
        assert 'type="text"' not in " ".join(password_inputs(html))


def test_the_admin_page_loads_the_control_for_all_its_password_fields(client):
    html = client.get("/admin").text
    assert "/static/js/password-toggle.js" in html
    fields = password_inputs(html)
    ids = [re.search(r'id="([^"]+)"', f).group(1) for f in fields if 'id="' in f]
    assert {"adminPassword", "staffKey", "curPw", "newPw", "newPw2"} <= set(ids)


def test_the_account_password_form_is_covered(client):
    client.post("/api/auth/signup", json=SIGNUP)
    html = client.get("/account").text
    assert "/static/js/password-toggle.js" in html
    assert len(password_inputs(html)) >= 3


def test_masking_stays_the_default(client):
    """Nothing is rendered as a visible text field: the toggle does the revealing in the browser."""
    for path in ("/", "/ui/signin", "/ui/signup", "/admin", "/forgot-password"):
        html = client.get(path).text
        assert 'name="password" type="text"' not in html
        assert 'type="text" autocomplete="current-password"' not in html
