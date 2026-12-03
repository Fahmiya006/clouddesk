"""End-to-end tests: the real agent talks HTTP to mock_server.py running in a thread."""

import threading

import pytest

from clouddesk_agent.agent import Agent
from clouddesk_agent.buffer import MetricBuffer
from clouddesk_agent.collector import MetricsCollector
from clouddesk_agent.config import load_config
from clouddesk_agent.sender import ApiSender, AuthError
from mock_server import MockState, start_mock_server


@pytest.fixture
def mock_api():
    state = MockState()
    server = start_mock_server(state)
    yield state, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def build(url, key="cd_agent_test", retries=3):
    config = load_config({"CLOUDDESK_API_URL": url, "CLOUDDESK_AGENT_KEY": key,
                          "CLOUDDESK_MAX_RETRIES": str(retries)})
    sender = ApiSender(config, sleep=lambda s: None)  # no real waiting in tests
    return Agent(config, MetricsCollector(), sender, threading.Event())


def test_one_cycle_sends_heartbeat_and_metrics(mock_api):
    state, url = mock_api
    build(url).run_once()
    assert len(state.heartbeats) == 1
    assert sum(len(p) for p in state.batches.values()) == 1


def test_outage_buffers_points_and_sends_them_later(mock_api):
    state, url = mock_api
    agent = build(url, retries=2)
    state.fail_first = 4  # heartbeat (2 tries) + metrics (2 tries) fail in cycle 1
    agent.run_once()
    assert state.batches == {} and len(agent.buffer) == 1
    agent.run_once()  # API is back: both points go in one batch
    assert sum(len(p) for p in state.batches.values()) == 2
    assert len(agent.buffer) == 0


def test_retried_batch_keeps_its_id(mock_api):
    state, url = mock_api
    agent = build(url, retries=1)
    state.fail_first = 2  # heartbeat + first metrics attempt
    agent.run_once()
    pending_id = agent.buffer.next_batch(100).batch_id
    agent.run_once()
    assert pending_id in state.batches  # same id -> server can ignore duplicates


def test_wrong_key_stops_agent(mock_api):
    _, url = mock_api
    with pytest.raises(AuthError):
        build(url, key="cd_agent_wrong").run_once()


def test_run_loop_stops_on_signal(mock_api):
    state, url = mock_api
    agent = build(url)
    t = threading.Thread(target=agent.run)
    t.start()
    agent.stop.set()
    t.join(timeout=5)
    assert not t.is_alive()


def test_buffer_drops_oldest_when_full():
    buf = MetricBuffer(max_points=3)
    for i in range(5):
        buf.add({"n": i})
    assert buf.dropped == 2
    assert [p["n"] for p in buf.next_batch(10).points] == [2, 3, 4]
