"""O laço de eventos da interface nunca pode parar por causa de uma exceção."""
import queue

from gtin_capture.ui.app import GTINApp


class FakeRoot:
    def __init__(self):
        self.scheduled = []

    def after(self, ms, fn):
        self.scheduled.append((ms, fn))


class FakeWorker:
    busy = False

    def poll(self):
        return None


def test_poll_survives_handler_exception():
    app = GTINApp.__new__(GTINApp)
    app.root = FakeRoot()
    app.worker = FakeWorker()
    app.hotkey_events = queue.Queue()
    app.hotkey_events.put("scan_screen")
    app.jobs = {}
    app.status_log = []
    app.set_status = lambda text, state="normal": app.status_log.append((text, state))

    def boom():
        raise OSError("falhou")

    app.scan_screen = boom
    GTINApp._poll(app)
    assert app.root.scheduled and app.root.scheduled[-1][1] == app._poll
    assert app.status_log and app.status_log[-1][1] == "danger"


class TimedWorker:
    def __init__(self, running):
        self.busy = True
        self.running = running
        self.cancelled = None

    def running_for(self):
        return self.running

    def cancel(self, reason):
        self.cancelled = reason
        self.busy = False


def _watch_app(worker, waited=0.0):
    import time

    from gtin_capture.storage.settings import Settings

    app = GTINApp.__new__(GTINApp)
    app.root = FakeRoot()
    app.worker = worker
    app.settings = Settings(timeout_s=13)
    app.timeout_job = None
    app._submitted_at = time.monotonic() - waited
    GTINApp._watch_timeout(app)
    return app


def test_timeout_counts_from_engine_start():
    assert _watch_app(TimedWorker(None), waited=30).worker.cancelled is None  # ainda aquecendo
    assert _watch_app(TimedWorker(12.9)).worker.cancelled is None
    assert _watch_app(TimedWorker(13.1)).worker.cancelled == "timeout"


def test_engine_that_never_starts_times_out():
    assert _watch_app(TimedWorker(None), waited=91).worker.cancelled == "timeout"
