"""Tests (Unit 19): Notfall-Erkennung ueber zuletzt bekannte Box-IPs."""
import types

from src.sonos_controller import PairMember, SonosController


def _fake_group(coord_ip: str, member_ips: list[str]):
    return types.SimpleNamespace(
        info=types.SimpleNamespace(
            coordinator_ip=coord_ip,
            members=[PairMember(uid=f"u{ip}", ip=ip, name=ip) for ip in member_ips],
        )
    )


def test_known_ips_dedupliziert():
    sc = SonosController()
    try:
        sc._groups = {"a": _fake_group("192.168.178.32",
                                       ["192.168.178.32", "192.168.178.130"])}
        assert sc._known_ips() == ["192.168.178.32", "192.168.178.130"]
    finally:
        sc._groups = {}
        sc.stop()


def test_probe_known_nimmt_nur_erreichbare(monkeypatch):
    sc = SonosController()
    versuche: list[str] = []

    class FakeSocket:
        def settimeout(self, _t):
            pass

        def connect(self, addr):
            versuche.append(addr[0])
            if addr[0].endswith(".200"):
                raise OSError("nicht erreichbar")

        def close(self):
            pass

    try:
        sc._groups = {"a": _fake_group("192.168.178.32",
                                       ["192.168.178.105", "192.168.178.200"])}
        monkeypatch.setattr("src.sonos_controller.socket",
                            types.SimpleNamespace(socket=FakeSocket))
        found = sc._probe_known()
        assert versuche == ["192.168.178.32", "192.168.178.105", "192.168.178.200"]
        assert len(found) == 2
    finally:
        sc._groups = {}
        sc.stop()
