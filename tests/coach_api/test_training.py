import io
import zipfile
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from coach_api import training
from coach_api.main import app
from racepred.ingest import app_export

from .conftest import signup


@pytest.fixture()
def owner(monkeypatch):
    monkeypatch.setattr(training, "settings", replace(training.settings, model_owner_email="head@example.com"))
    monkeypatch.setenv("TRAINING_KEY", "k" * 40)


def test_only_the_model_owner_can_download(client, owner, tmp_path):
    assert signup(client)["model_owner"] is True
    a = client.post("/athletes", json={"first_name": "Unique", "last_name": "Surname", "sex": "Boys"}).json()
    client.post(f"/athletes/{a['id']}/marks", json={"date": "2026-04-10", "event": "400m", "mark": 52})
    r = client.get("/training/export")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert sorted(z.namelist()) == ["marks.csv", "workouts.csv"]
        text = z.read("marks.csv").decode()
    assert "52.0" in text and "Surname" not in text and "Test HS" not in text

    (tmp_path / "data.zip").write_bytes(r.content)  # and the model fitting can read it
    (team,) = app_export.read(tmp_path / "data.zip").values()
    assert [[m.mark for m in marks] for _, marks in team.values()] == [[52.0]]

    other = TestClient(app)
    assert signup(other, email="other@example.com", team="Rival HS")["model_owner"] is False
    assert other.get("/training/export").status_code == 404
    assert TestClient(app).get("/training/export").status_code == 401


def test_nobody_can_download_until_an_owner_is_set(client, monkeypatch):
    monkeypatch.setattr(training, "settings", replace(training.settings, model_owner_email=""))
    signup(client)
    assert client.get("/auth/me").json()["model_owner"] is False
    assert client.get("/training/export").status_code == 404


def test_download_says_when_the_key_is_missing(client, owner, monkeypatch):
    monkeypatch.delenv("TRAINING_KEY")
    signup(client)
    assert client.get("/training/export").status_code == 503
