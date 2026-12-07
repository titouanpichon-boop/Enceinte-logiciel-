"""Agent Bluetooth de l'enceinte (service enceinte-bt-agent).

- Nomme l'adaptateur « Ferrofluid One », le rend visible et appairable en
  permanence.
- Accepte l'appairage sans code (« Just Works » : l'enceinte n'a ni clavier ni
  écran de saisie) et marque l'appareil comme de confiance, pour qu'il se
  reconnecte ensuite tout seul.
- N'autorise que les profils audio (A2DP, AVRCP).

Dépendances : python3-dbus, python3-gi (boucle GLib).
Lancement : python3 -m enceinte.bt_agent [--name "Ferrofluid One"]
"""
from __future__ import annotations

import argparse
import sys

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

BUS = "org.bluez"
AGENT_PATH = "/fr/enceinte/agent"
CAPABILITY = "NoInputNoOutput"

# UUID des profils autorisés (AVRCP, A2DP)
ALLOWED_UUIDS = {
    "0000110a-0000-1000-8000-00805f9b34fb",  # Audio Source
    "0000110b-0000-1000-8000-00805f9b34fb",  # Audio Sink
    "0000110c-0000-1000-8000-00805f9b34fb",  # A/V Remote Control Target
    "0000110d-0000-1000-8000-00805f9b34fb",  # Advanced Audio Distribution
    "0000110e-0000-1000-8000-00805f9b34fb",  # A/V Remote Control
    "0000110f-0000-1000-8000-00805f9b34fb",  # A/V Remote Control Controller
    "00001200-0000-1000-8000-00805f9b34fb",  # PnP Information
}


class Rejected(dbus.DBusException):
    _dbus_error_name = "org.bluez.Error.Rejected"


def log(*a):
    print(*a, flush=True)


class Agent(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, AGENT_PATH)
        self.bus = bus

    def _trust(self, device):
        props = dbus.Interface(self.bus.get_object(BUS, device), "org.freedesktop.DBus.Properties")
        props.Set("org.bluez.Device1", "Trusted", dbus.Boolean(True))
        try:
            name = props.Get("org.bluez.Device1", "Alias")
        except dbus.DBusException:
            name = device
        log(f"appareil de confiance : {name}")

    @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
    def Release(self):
        log("agent libéré")

    @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
    def AuthorizeService(self, device, uuid):
        if str(uuid).lower() not in ALLOWED_UUIDS:
            log(f"service refusé {uuid}")
            raise Rejected("service non audio")
        self._trust(device)

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="s")
    def RequestPinCode(self, device):
        self._trust(device)
        return "0000"

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="u")
    def RequestPasskey(self, device):
        self._trust(device)
        return dbus.UInt32(0)

    @dbus.service.method("org.bluez.Agent1", in_signature="ouq", out_signature="")
    def DisplayPasskey(self, device, passkey, entered):
        pass

    @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
    def DisplayPinCode(self, device, pincode):
        pass

    @dbus.service.method("org.bluez.Agent1", in_signature="ou", out_signature="")
    def RequestConfirmation(self, device, passkey):
        self._trust(device)

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="")
    def RequestAuthorization(self, device):
        self._trust(device)

    @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
    def Cancel(self):
        log("appairage annulé")


def setup_adapter(bus, name: str) -> None:
    manager = dbus.Interface(bus.get_object(BUS, "/"), "org.freedesktop.DBus.ObjectManager")
    for path, ifaces in manager.GetManagedObjects().items():
        if "org.bluez.Adapter1" not in ifaces:
            continue
        props = dbus.Interface(bus.get_object(BUS, path), "org.freedesktop.DBus.Properties")
        props.Set("org.bluez.Adapter1", "Powered", dbus.Boolean(True))
        props.Set("org.bluez.Adapter1", "Alias", dbus.String(name))
        props.Set("org.bluez.Adapter1", "DiscoverableTimeout", dbus.UInt32(0))
        props.Set("org.bluez.Adapter1", "PairableTimeout", dbus.UInt32(0))
        props.Set("org.bluez.Adapter1", "Discoverable", dbus.Boolean(True))
        props.Set("org.bluez.Adapter1", "Pairable", dbus.Boolean(True))
        log(f"adaptateur {path} : « {name} », visible et appairable")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Agent Bluetooth de l'enceinte")
    p.add_argument("--name", default="Ferrofluid One")
    args = p.parse_args(argv)

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    Agent(bus)
    mgr = dbus.Interface(bus.get_object(BUS, "/org/bluez"), "org.bluez.AgentManager1")
    mgr.RegisterAgent(AGENT_PATH, CAPABILITY)
    mgr.RequestDefaultAgent(AGENT_PATH)
    log("agent Bluetooth prêt")

    loop = GLib.MainLoop()

    def keep_visible():   # BlueZ peut remettre Discoverable à faux (redémarrage, etc.)
        try:
            setup_adapter(bus, args.name)
        except dbus.DBusException as e:
            log(f"adaptateur indisponible : {e}")
        return False

    keep_visible()

    def on_props(interface, changed, invalidated, path=None):
        if interface == "org.bluez.Adapter1" and changed.get("Discoverable") is False:
            GLib.timeout_add_seconds(1, keep_visible)
        if interface == "org.bluez.Adapter1" and changed.get("Powered") is True:
            GLib.timeout_add_seconds(1, keep_visible)

    bus.add_signal_receiver(on_props, "PropertiesChanged", "org.freedesktop.DBus.Properties",
                            BUS, path_keyword="path")
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
