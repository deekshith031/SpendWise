import pytest
from fastapi.testclient import TestClient

from app import app
from database.db import get_db

client = TestClient(app)


@pytest.fixture
def stub_db():
    """Replace get_db so POST /register never opens the real database.

    Only for tests that stop before any query (e.g. the terms check).
    """

    def _no_db():
        yield None

    app.dependency_overrides[get_db] = _no_db
    yield
    app.dependency_overrides.pop(get_db, None)


def test_terms_page_renders():
    response = client.get("/terms")
    assert response.status_code == 200
    assert "<h1 class=\"legal-title\">Terms &amp; Conditions</h1>" in response.text
    assert "<title>Terms &amp; Conditions — SpendWise</title>" in response.text
    assert "Last updated" in response.text


def test_privacy_page_renders():
    response = client.get("/privacy")
    assert response.status_code == 200
    assert "<h1 class=\"legal-title\">Privacy Policy</h1>" in response.text
    assert "<title>Privacy Policy — SpendWise</title>" in response.text
    assert "Last updated" in response.text


def _footer(html: str) -> str:
    start = html.index("<footer")
    return html[start:html.index("</footer>", start)]


def test_footer_links_on_landing_and_auth_pages():
    for path in ("/", "/login", "/register"):
        response = client.get(path)
        assert response.status_code == 200
        footer = _footer(response.text)
        assert 'href="http://testserver/terms"' in footer, path
        assert 'href="http://testserver/privacy"' in footer, path


def test_footer_links_resolve():
    footer = _footer(client.get("/").text)
    for url in ("http://testserver/terms", "http://testserver/privacy"):
        assert f'href="{url}"' in footer
        assert client.get(url).status_code == 200


def test_register_page_has_terms_checkbox_and_links():
    response = client.get("/register")
    assert response.status_code == 200
    html = response.text
    assert 'type="checkbox" id="accept_terms" name="accept_terms"' in html
    form = html[html.index("<form"):html.index("</form>")]
    assert "required" in form[form.index('name="accept_terms"'):]
    assert 'href="http://testserver/terms"' in form
    assert 'href="http://testserver/privacy"' in form


def test_register_without_accepting_terms_shows_error(stub_db):
    response = client.post(
        "/register",
        data={"name": "Asha Rao", "email": "asha@example.com", "password": "secret123", "confirm_password": "secret123"},
    )
    assert response.status_code == 200
    assert "Please accept the Terms &amp; Conditions and Privacy Policy" in response.text
    assert 'value="Asha Rao"' in response.text
    assert 'value="asha@example.com"' in response.text


# Successful registration (terms accepted) is covered in tests/test_register.py,
# against the isolated test database.
