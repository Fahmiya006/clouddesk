"""Predictive insights: spike detection (Z-score / Isolation Forest) and disk forecasts."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app.core.database import SessionLocal
from app.core.models import utcnow
from app.modules.insights.anomaly import detect_spikes, isolation_forest_mask, zscore_mask
from app.modules.insights.forecast import classify, forecast_disk
from app.modules.servers.models import MetricPoint, Server

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


def frame(values, step=timedelta(minutes=5), column="cpu_percent", **extra):
    times = [NOW - step * (len(values) - 1 - i) for i in range(len(values))]
    return pd.DataFrame({"t": pd.to_datetime(times, utc=True), column: values, **extra})


def noisy(n, level, spread=2.0, seed=1):
    return list(level + np.random.default_rng(seed).normal(0, spread, n))


# --- Z-score -------------------------------------------------------------------------


def test_zscore_flags_a_clear_spike():
    values = noisy(100, 30)
    values[60:63] = [95, 97, 96]
    spikes = detect_spikes(frame(values, memory_percent=[50.0] * 100))
    assert len(spikes) == 1
    spike = spikes[0]
    assert spike.metric == "cpu_percent"
    assert spike.peak == 97
    assert 28 < spike.baseline < 32
    assert spike.score > 3
    assert spike.end - spike.start == timedelta(minutes=10)  # 3 points grouped into 1 spike


def test_zscore_ignores_normal_noise_and_flat_lines():
    # Pure chance can push one noisy point past 3 deviations, but it is only a few
    # points above normal, so it is not reported as a spike.
    assert detect_spikes(frame(noisy(200, 40))) == []
    assert not zscore_mask(pd.Series([50.0] * 50)).any()  # std = 0: nothing is unusual


def test_too_little_history_gives_no_spikes():
    assert detect_spikes(frame([10, 10, 10, 99])) == []


def test_dips_and_tiny_wiggles_are_not_reported():
    values = noisy(100, 60, spread=0.3)
    values[50] = 5  # a dip, not a spike
    values[70] = 64  # unusual statistically, but only ~4 points above normal
    assert detect_spikes(frame(values)) == []


def test_multiple_separate_spikes_on_two_metrics():
    cpu, mem = noisy(150, 20), noisy(150, 40, seed=2)
    cpu[30], cpu[100] = 90, 92
    mem[120] = 95
    spikes = detect_spikes(frame(cpu, memory_percent=mem))
    assert sorted((s.metric, s.peak) for s in spikes) == [
        ("cpu_percent", 90),
        ("cpu_percent", 92),
        ("memory_percent", 95),
    ]


# --- Isolation Forest ------------------------------------------------------------------


def test_isolation_forest_finds_the_outlier_and_is_repeatable():
    cpu, mem = noisy(200, 25), noisy(200, 45, seed=3)
    cpu[150], mem[150] = 96, 92
    data = frame(cpu, memory_percent=mem)
    first = detect_spikes(data, method="isolation_forest")
    second = detect_spikes(data, method="isolation_forest")
    assert {(s.metric, s.peak) for s in first} >= {("cpu_percent", 96), ("memory_percent", 92)}
    assert [(s.metric, s.start) for s in first] == [(s.metric, s.start) for s in second]


def test_isolation_forest_handles_tiny_or_constant_input():
    assert not isolation_forest_mask(pd.DataFrame({"a": [1.0, 2.0]})).any()
    assert not isolation_forest_mask(pd.DataFrame({"a": [5.0] * 50})).any()


# --- Disk forecast (linear regression) -------------------------------------------------------


def disk(values, step=timedelta(hours=1)):
    return frame(values, step=step, column="disk_percent")


def test_steady_growth_predicts_when_disk_hits_95():
    # 50% -> 74% over 48 hours = +0.5% per hour, so 95% is 42 hours after the last point.
    data = disk([50 + 0.5 * h for h in range(49)])
    result = forecast_disk(data, NOW)
    assert result.status == "warning"
    assert result.growth_per_day == pytest.approx(12.0)
    assert result.hours_left == pytest.approx(42.0, abs=0.1)
    assert result.hits_threshold_at == NOW + timedelta(hours=42)
    assert result.confidence == pytest.approx(1.0)


def test_fast_growth_is_critical_and_full_disk_is_full():
    assert forecast_disk(disk([80 + h for h in range(12)]), NOW).status == "critical"
    full = forecast_disk(disk([90, 92, 94, 95, 96, 97, 97]), NOW)
    assert full.status == "full"
    assert full.hours_left == 0


def test_flat_or_shrinking_disk_is_stable():
    for values in ([60.0] * 24, [70 - 0.1 * h for h in range(24)]):
        result = forecast_disk(disk(values), NOW)
        assert result.status == "stable"
        assert result.hits_threshold_at is None


def test_very_slow_growth_more_than_a_year_away_is_stable():
    result = forecast_disk(disk([10 + 0.003 * h for h in range(100)]), NOW)
    assert result.status == "stable"
    assert result.growth_per_day == pytest.approx(0.07, abs=0.01)


def test_noisy_data_has_lower_confidence():
    values = [50 + 0.5 * h + (8 if h % 2 else -8) for h in range(48)]
    result = forecast_disk(disk(values), NOW)
    assert result.status in ("warning", "critical")
    assert result.confidence < 0.9


def test_not_enough_data():
    assert forecast_disk(disk([50, 51, 52]), NOW).status == "insufficient_data"
    # Plenty of points, but only 10 minutes of history.
    short = disk([50 + i for i in range(10)], step=timedelta(minutes=1))
    assert forecast_disk(short, NOW).status == "insufficient_data"


@pytest.mark.parametrize(
    ("hours", "status"), [(5, "critical"), (24, "critical"), (100, "warning"), (500, "ok")]
)
def test_classify(hours, status):
    assert classify(hours) == status


# --- Endpoint --------------------------------------------------------------------------------


@pytest.fixture
def db(alice):
    with SessionLocal() as session:
        yield session


def make_server(client, org_id, name):
    return client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": name}).json()["server"]["id"]


def seed(db, server_id, *, spike=True, disk_growth_per_hour=0.5):
    """24 h of 5-minute CPU/memory points and 3 days of hourly disk points."""
    server = db.get(Server, server_id)
    now = utcnow()
    rng = np.random.default_rng(7)
    for i in range(288):
        cpu = 95.0 if spike and i == 250 else float(20 + rng.normal(0, 1.5))
        db.add(
            MetricPoint(
                server_id=server.id,
                org_id=server.org_id,
                recorded_at=now - timedelta(minutes=5 * (288 - i)) + timedelta(seconds=30),
                cpu_percent=cpu,
                memory_percent=float(40 + rng.normal(0, 1.5)),
            )
        )
    for h in range(72):
        db.add(
            MetricPoint(
                server_id=server.id,
                org_id=server.org_id,
                recorded_at=now - timedelta(hours=72 - h) + timedelta(minutes=30),
                disk_percent=40 + disk_growth_per_hour * h,
            )
        )
    db.commit()


def test_predictive_insights_endpoint(alice, db):
    client, org_id = alice
    busy = make_server(client, org_id, "db-1")
    quiet = make_server(client, org_id, "web-1")
    seed(db, busy)
    seed(db, quiet, spike=False, disk_growth_per_hour=0)
    make_server(client, org_id, "new-box")  # no data at all

    body = client.get(f"/api/v1/orgs/{org_id}/insights/predictive").json()
    assert body["method"] == "zscore"
    assert body["servers_analyzed"] == 3
    assert [(s["server_name"], s["metric"], s["peak"]) for s in body["spikes"]] == [
        ("db-1", "cpu_percent", 95.0)
    ]
    forecasts = {f["server_name"]: f for f in body["disk_forecasts"]}
    assert forecasts["db-1"]["status"] == "warning"  # ~75% growing 12%/day -> < 7 days
    assert 30 < forecasts["db-1"]["hours_left"] < 60
    assert forecasts["web-1"]["status"] == "stable"
    assert forecasts["new-box"]["status"] == "insufficient_data"
    # Most urgent first.
    assert body["disk_forecasts"][0]["server_name"] == "db-1"

    forest = client.get(f"/api/v1/orgs/{org_id}/insights/predictive?method=isolation_forest")
    assert forest.status_code == 200
    assert any(s["peak"] == 95.0 for s in forest.json()["spikes"])
    bad = client.get(f"/api/v1/orgs/{org_id}/insights/predictive?method=magic")
    assert bad.status_code == 422


def test_predictive_insights_are_isolated_per_org(alice, bob, db):
    client, org_id = alice
    seed(db, make_server(client, org_id, "alice-db"))
    bob_client, bob_org = bob

    assert bob_client.get(f"/api/v1/orgs/{org_id}/insights/predictive").status_code == 404
    body = bob_client.get(f"/api/v1/orgs/{bob_org}/insights/predictive").json()
    assert body["servers_analyzed"] == 0
    assert body["spikes"] == [] and body["disk_forecasts"] == []


def test_predictive_insights_need_login(make_client, alice):
    _, org_id = alice
    assert make_client().get(f"/api/v1/orgs/{org_id}/insights/predictive").status_code == 401
