"""End-to-end tests against the trained bundle and the shipped data (skipped if missing)."""

import pytest

from src.predict import BUNDLE, build_state, predict

pytestmark = pytest.mark.skipif(not BUNDLE.exists(), reason="run python train.py first")


@pytest.fixture(scope="module")
def state():
    from src.data_update import load_all
    return build_state(load_all())


def test_predict_returns_valid_probabilities(state):
    r = predict("Arsenal", "Chelsea", state, odds={"home": 1.9, "draw": 3.6, "away": 4.2})
    assert sum(r["probabilities"].values()) == pytest.approx(1.0)
    assert all(0 < v < 1 for v in r["probabilities"].values())
    assert r["expected_goals"]["home"] > 0 and r["expected_goals"]["away"] > 0
    assert len(r["form"]["home_overall"]) == 5
    assert {v["outcome"] for v in r["market"]["value"]} == {"home", "draw", "away"}


def test_strong_home_side_is_favoured(state):
    teams = state.snapshot[state.snapshot.Division == "E0"].sort_values("Rating")
    strong, weak = teams.index[-1], teams.index[0]
    p = predict(strong, weak, state)["probabilities"]
    assert p["home"] > p["away"]


def test_bad_input(state):
    with pytest.raises(KeyError):
        predict("Not A Club FC", "Chelsea", state)
    with pytest.raises(ValueError):
        predict("Arsenal", "Arsenal", state)


def test_api(state):
    from fastapi.testclient import TestClient
    from api.main import app
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/teams", params={"league": "E0"}).json()
        ok = client.post("/api/predict", json={"home_team": "Arsenal", "away_team": "Chelsea"})
        assert ok.status_code == 200 and "probabilities" in ok.json()
        assert client.post("/api/predict", json={"home_team": "Nope", "away_team": "Chelsea"}).status_code == 404
        assert client.post("/api/predict", json={"home_team": "Arsenal", "away_team": "Chelsea",
                                             "odds": {"home": 0.5, "draw": 3, "away": 4}}).status_code == 422
        assert client.get("/api/rankings", params={"league": "E0"}).json()[0]["elo"] > 1500
        assert client.get("/api/elo-history", params={"team": "Arsenal"}).json()
        st = client.get("/api/status").json()
        assert st["coverage"][0]["league"] == "E0" and st["matches"] > 200_000
        assert "test_1x2" in client.get("/api/metrics").json()
