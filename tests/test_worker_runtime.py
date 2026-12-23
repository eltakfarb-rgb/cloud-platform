from worker.handlers import HANDLERS


def test_no_provider_handlers_are_enabled_by_default():
    # Safe default: a new deployment must not consume jobs or simulate compute.
    assert HANDLERS == {}
