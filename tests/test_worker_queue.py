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
