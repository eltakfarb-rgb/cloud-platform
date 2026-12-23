from worker.handlers import HANDLERS


def test_no_provider_handlers_are_enabled_by_default():
    # Safe default: a new deployment must not consume jobs or simulate compute.
    assert HANDLERS == {}


def test_worker_does_not_claim_jobs_without_handlers(monkeypatch):
    from worker import main as worker_main

    def unexpected_claim(*args, **kwargs):
        raise AssertionError("claim must not be called without registered handlers")

    monkeypatch.setattr(worker_main, "claim_next_job", unexpected_claim)
    assert worker_main.run_once("worker-test-01", 90) is False
