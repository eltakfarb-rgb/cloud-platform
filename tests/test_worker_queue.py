import pytest

from worker.queue import _retry_delay_seconds, _validate_worker


def test_retry_delay_uses_bounded_exponential_backoff():
    assert [_retry_delay_seconds(n) for n in range(1, 5)] == [5, 10, 20, 40]
    assert _retry_delay_seconds(20) == 3600


@pytest.mark.parametrize("attempts", [0, -1])
def test_retry_delay_rejects_invalid_attempt_count(attempts):
    with pytest.raises(ValueError):
        _retry_delay_seconds(attempts)


def test_worker_id_validation():
    _validate_worker("worker-east-1", 90)


@pytest.mark.parametrize("worker_id", ["", "ab", " "])
def test_worker_id_must_be_meaningful(worker_id):
    with pytest.raises(ValueError):
        _validate_worker(worker_id)


@pytest.mark.parametrize("lease_seconds", [14, 3601, 0])
def test_lease_duration_is_bounded(lease_seconds):
    with pytest.raises(ValueError):
        _validate_worker("worker-east-1", lease_seconds)


def test_claim_next_job_binds_operation_allowlist_before_worker_and_lease(monkeypatch):
    import worker.queue as queue

    class Cursor:
        def __init__(self):
            self.calls = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params):
            self.calls.append((sql, params))

        def fetchone(self):
            return None

    class Connection:
        def __init__(self, cursor):
            self._cursor = cursor

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return self._cursor

    cursor = Cursor()
    monkeypatch.setattr(queue, "get_connection", lambda: Connection(cursor))

    result = queue.claim_next_job(
        "worker-east-1",
        lease_seconds=120,
        operations=["node.create", "node.inspect"],
    )

    assert result is None
    assert len(cursor.calls) == 2
    assert cursor.calls[0][1] == (["node.create", "node.inspect"],)
    assert cursor.calls[1][1] == (["node.create", "node.inspect"], "worker-east-1", 120)

