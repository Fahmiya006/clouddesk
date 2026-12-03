from collections import namedtuple

from clouddesk_agent import collector as collector_mod
from clouddesk_agent.collector import MetricsCollector, host_info

EXPECTED_FIELDS = {"recorded_at", "cpu_percent", "memory_percent", "disk_percent", "load_1m",
                   "net_in_bytes_per_sec", "net_out_bytes_per_sec"}


def test_point_has_exactly_the_api_fields():
    point = MetricsCollector().collect()
    assert set(point) == EXPECTED_FIELDS
    for name in ("cpu_percent", "memory_percent", "disk_percent"):
        assert 0 <= point[name] <= 100
    assert point["recorded_at"].endswith("Z")


Net = namedtuple("Net", "bytes_recv bytes_sent")


def test_network_rate_is_bytes_per_second(monkeypatch):
    readings = iter([Net(1000, 500), Net(3000, 1500), Net(10, 10)])
    monkeypatch.setattr(collector_mod.psutil, "net_io_counters", lambda pernic: next(readings))
    times = iter([0.0, 2.0, 4.0])
    c = MetricsCollector(clock=lambda: next(times))
    first = c.collect()
    assert first["net_in_bytes_per_sec"] == 1000  # (3000-1000)/2s
    assert first["net_out_bytes_per_sec"] == 500
    second = c.collect()  # counters went backwards (reset) -> no rate this time
    assert second["net_in_bytes_per_sec"] is None


def test_no_network_rate_when_readings_are_too_close(monkeypatch):
    monkeypatch.setattr(collector_mod.psutil, "net_io_counters",
                        lambda pernic: Net(100, 100))
    times = iter([0.0, 0.01])
    assert MetricsCollector(clock=lambda: next(times)).collect()["net_in_bytes_per_sec"] is None


def test_host_info_contains_no_personal_data():
    info = host_info()
    assert set(info) == {"hostname", "os", "agent_version", "uptime_seconds", "os_details"}
    assert set(info["os_details"]) == {"system", "release", "machine"}
    assert info["uptime_seconds"] > 0
