import socket
from types import SimpleNamespace

from kamerachi.panel.networks import classify, list_networks

from .panel_fixtures import logged_in, make_ctx


def addr(ip: str, mask: str, family: int = socket.AF_INET) -> SimpleNamespace:
    return SimpleNamespace(family=family, address=ip, netmask=mask)


def up(is_up: bool = True) -> SimpleNamespace:
    return SimpleNamespace(isup=is_up)


def test_classify_linux_and_windows_names() -> None:
    assert classify("enp3s0") == "lan"
    assert classify("eth0") == "lan"
    assert classify("Ethernet 2") == "lan"
    assert classify("Подключение по локальной сети") == "lan"
    assert classify("wlp2s0") == "wifi"
    assert classify("Wi-Fi") == "wifi"
    assert classify("Беспроводная сеть") == "wifi"
    assert classify("usb0") == "other"


def test_classify_skips_virtual() -> None:
    for name in ("lo", "docker0", "br-1a2b", "veth12", "virbr0", "tailscale0", "vEthernet (WSL)",
                 "VirtualBox Host-Only Network", "VMware Network Adapter VMnet8", "tun0"):
        assert classify(name) is None, name


def test_list_networks_lan_first_with_scan_range() -> None:
    addrs = {
        "wlp2s0": [addr("192.168.1.34", "255.255.255.0")],
        "enp3s0": [addr("192.168.10.5", "255.255.255.0"), addr("fe80::1", "", socket.AF_INET6)],
    }
    stats = {"wlp2s0": up(), "enp3s0": up()}
    nets = list_networks(addrs, stats)
    assert [n["kind"] for n in nets] == ["lan", "wifi"]
    lan = nets[0]
    assert lan["ip"] == "192.168.10.5" and lan["network"] == "192.168.10.0/24"
    assert (lan["ip_from"], lan["ip_to"]) == ("192.168.10.2", "192.168.10.254")
    assert lan["conflict"] is False


def test_list_networks_filters_down_public_loopback_linklocal_virtual() -> None:
    addrs = {
        "enp3s0": [addr("192.168.10.5", "255.255.255.0")],
        "eth1": [addr("8.8.8.8", "255.255.255.0")],
        "eth2": [addr("169.254.3.4", "255.255.0.0")],
        "lo": [addr("127.0.0.1", "255.0.0.0")],
        "docker0": [addr("172.17.0.1", "255.255.0.0")],
        "eth3": [addr("10.0.0.7", "255.255.255.0")],
    }
    stats = {name: up() for name in addrs} | {"eth3": up(False)}
    assert [n["name"] for n in list_networks(addrs, stats)] == ["enp3s0"]


def test_large_network_scans_own_slash24_only() -> None:
    nets = list_networks({"eth0": [addr("10.20.30.40", "255.255.0.0")]}, {"eth0": up()})
    assert nets[0]["network"] == "10.20.0.0/16"
    assert (nets[0]["ip_from"], nets[0]["ip_to"]) == ("10.20.30.2", "10.20.30.254")


def test_small_network_uses_its_own_hosts() -> None:
    nets = list_networks({"eth0": [addr("192.168.5.130", "255.255.255.192")]}, {"eth0": up()})
    assert (nets[0]["ip_from"], nets[0]["ip_to"]) == ("192.168.5.129", "192.168.5.190")


def test_same_subnet_on_lan_and_wifi_is_conflict() -> None:
    addrs = {"eth0": [addr("192.168.1.5", "255.255.255.0")], "wlan0": [addr("192.168.1.6", "255.255.255.0")]}
    nets = list_networks(addrs, {"eth0": up(), "wlan0": up()})
    assert all(n["conflict"] for n in nets)


def test_networks_endpoint(tmp_path) -> None:
    client = logged_in(make_ctx(tmp_path, networks=lambda: [{"name": "eth0", "kind": "lan"}]))
    body = client.get("/api/networks").json()
    assert body["success"] is True
    assert body["data"] == [{"name": "eth0", "kind": "lan"}]


def test_networks_endpoint_requires_login(tmp_path) -> None:
    from fastapi.testclient import TestClient

    from kamerachi.panel.app import create_panel

    response = TestClient(create_panel(make_ctx(tmp_path))).get("/api/networks")
    assert response.status_code == 401
