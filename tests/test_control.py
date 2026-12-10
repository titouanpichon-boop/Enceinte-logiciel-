"""Canal de commande : socket Unix (Pi) ou TCP local (Windows)."""
from pathlib import Path

from enceinte import control
from enceinte.display.control_server import ControlServer


def test_tcp_channel():
    srv = ControlServer("tcp:0")
    srv.start()
    try:
        assert srv.addr[0] == "127.0.0.1" and srv.port   # jamais ouvert au réseau
        srv.publish({"mode": "clock"}, None)
        assert control.request({"cmd": "state"}, f"tcp:{srv.port}")["state"] == {"mode": "clock"}
    finally:
        srv.stop()


def test_windows_uses_tcp(monkeypatch):
    monkeypatch.setattr(control, "tcp_mode", lambda: True)
    assert control.resolve("data/ctl.sock") == ("127.0.0.1", control.DEFAULT_PORT)
    monkeypatch.setenv("ENCEINTE_CONTROL_PORT", "9000")
    assert control.resolve(None) == ("127.0.0.1", 9000)
    monkeypatch.setattr(control, "tcp_mode", lambda: False)
    assert control.resolve("/run/enceinte/ctl.sock") == Path("/run/enceinte/ctl.sock")
