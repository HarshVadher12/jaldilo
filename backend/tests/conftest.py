import os
import tempfile

# Must be set before the app (and its engine) is imported.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["SCRAPE_INTERVAL_MINUTES"] = "0"
os.environ["SCRAPE_ADAPTERS"] = "mock"
os.environ["JWT_SECRET"] = "test-secret"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import seed  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    seed.run()  # fresh, deterministic data for every test
    with TestClient(app) as c:
        yield c


def login(client, email, password):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def admin(client):
    return login(client, "admin@quickkart.dev", "Admin@123")


@pytest.fixture()
def customer(client):
    return login(client, "priya@example.com", "Customer@123")


@pytest.fixture()
def vendor1(client):
    return login(client, "ravi@freshmart.in", "Vendor@123")


@pytest.fixture()
def vendor2(client):
    return login(client, "anita@greenbasket.in", "Vendor@123")
