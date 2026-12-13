"""Mise à jour automatique de la simulation (archive GitHub simulée)."""
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import miseajour  # noqa: E402

SHA = "a" * 40


def make_zip(path, files, comment=SHA):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr("Enceinte-logiciel--HEAD/" + name, data)
        z.comment = comment.encode()
    return path


def test_apply_zip_replaces_in_place(tmp_path):
    root = tmp_path / "logiciel"
    (root / "enceinte").mkdir(parents=True)
    (root / "enceinte" / "ancien.py").write_text("x")            # disparu : supprimé
    (root / "enceinte" / "app.py").write_text("vieux")
    (root / "perso.txt").write_text("à garder")                  # hors de nos dossiers : gardé
    (root / "VERSION").write_text("b" * 40)
    z = make_zip(tmp_path / "a.zip", {"enceinte/app.py": "neuf", "enceinte/nouveau/m.py": "m",
                                     "tools/pc.py": "pc", "README.md": "lisez-moi"})
    assert miseajour.apply_zip(z, root) == SHA
    assert (root / "enceinte" / "app.py").read_text() == "neuf"
    assert (root / "enceinte" / "nouveau" / "m.py").exists()
    assert not (root / "enceinte" / "ancien.py").exists()
    assert (root / "perso.txt").exists()
    assert miseajour.installed_version(root) == SHA


def test_apply_zip_rejects_bad_archives(tmp_path):
    import pytest
    root = tmp_path / "r"
    root.mkdir()
    bad = tmp_path / "b.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("x/../../evil.py", "x")
    with pytest.raises(ValueError):
        miseajour.apply_zip(bad, root)
    with pytest.raises(ValueError):   # pas le logiciel de l'enceinte
        miseajour.apply_zip(make_zip(tmp_path / "c.zip", {"autre.txt": "x"}), root)
    assert not (root / "VERSION").exists()


def test_update_flow(tmp_path, monkeypatch):
    root = tmp_path / "logiciel"
    (root / "enceinte").mkdir(parents=True)
    (root / "requirements-pc.txt").write_text("pygame\n")
    data = make_zip(tmp_path / "z.zip", {"enceinte/app.py": "neuf",
                                         "requirements-pc.txt": "pygame\nrequests\n"}).read_bytes()
    monkeypatch.setattr(miseajour, "_get", lambda url, timeout, accept=None: SHA.encode())

    def fake_zip(on_progress, expected):
        for i in range(1, 5):
            on_progress(i / 4 * 0.97)
        return data
    monkeypatch.setattr(miseajour, "_get_zip", fake_zip)
    pip = []
    monkeypatch.setattr(miseajour, "install_requirements", lambda r, python=None: pip.append(r))
    assert miseajour.update_available(root) == (True, SHA)
    msgs = []
    assert miseajour.update(root, lambda text, frac: msgs.append(frac)) == SHA
    assert pip == [root]                       # la liste des modules a changé : réinstallés
    assert miseajour.update_available(root) == (False, SHA)
    assert msgs == sorted(msgs) and msgs[-1] == 1.0          # progression croissante, jusqu'à 100 %
    assert (root / miseajour.SIZE_FILE).read_text() == str(len(data))


def test_offline_and_dev_checkout(tmp_path, monkeypatch):
    def offline(*a, **k):
        raise OSError("pas d'Internet")
    monkeypatch.setattr(miseajour, "_get", offline)
    monkeypatch.setattr(miseajour, "_download", offline)
    assert miseajour.latest_version() is None
    assert miseajour.update_available(tmp_path) == (False, None)
    assert miseajour.update(tmp_path) is None
    (tmp_path / ".git").mkdir()
    assert not miseajour.can_update(tmp_path)  # dépôt git : jamais de mise à jour automatique


def test_remote_update_button(tmp_path):
    import time
    from enceinte.remote.server import create_app
    app = create_app(str(tmp_path / "s.sock"), str(tmp_path / "c.json"), str(tmp_path / "v"))
    web = app.test_client()
    assert web.get("/api/version").get_json()["supported"] is False   # enceinte (Pi) : pas de bouton
    called = []
    app.config["restart"] = lambda: called.append(1)
    app.config["version_info"] = {"current": "b" * 40, "latest": SHA, "available": True,
                                  "supported": True}
    v = web.get("/api/version").get_json()
    assert v == {"current": "bbbbbbb", "latest": "aaaaaaa", "available": True, "supported": True,
                 "progress": None}
    assert web.post("/api/update", base_url="http://enceinte.local").status_code == 403
    assert web.post("/api/update", base_url="http://localhost:8080").status_code == 202
    assert called == [1]
