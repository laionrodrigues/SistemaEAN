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
