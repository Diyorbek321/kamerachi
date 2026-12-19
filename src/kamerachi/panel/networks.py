"""Kompyuterning lokal tarmoqlari (LAN kabel / Wi-Fi) — kamera qidiruv oralig'ini taklif qilish uchun.

Kompyuterda ham LAN, ham Wi-Fi bo'lishi mumkin (masalan kabel — kameralar switch'iga,
Wi-Fi — internetga). Panel har birini ko'rsatadi, foydalanuvchi kameralar qaysi tarmoqdaligini tanlaydi.
"""

from __future__ import annotations

import ipaddress
import socket
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

# Kameralar bo'lmaydigan virtual tarmoqlar (Docker, VPN, virtual mashina, WSL).
VIRTUAL_MARKERS = ("docker", "br-", "veth", "virbr", "vmnet", "vmware", "virtualbox", "vbox", "vethernet",
                   "tailscale", "zerotier", "wireguard", "tun", "tap", "hyper-v", "loopback")
WIFI_MARKERS = ("wi-fi", "wifi", "wlan", "wireless", "беспровод")
LAN_MARKERS = ("ethernet", "local area connection", "локальн", "подключение")
KIND_ORDER = {"lan": 0, "wifi": 1, "other": 2}
MAX_SCAN_PREFIX = 24  # katta tarmoqda faqat kompyuterning o'z /24 qismi qidiriladi (tez)


def classify(name: str) -> str | None:
    """Tarmoq kartasi turi: 'lan', 'wifi', 'other' yoki None (virtual — ko'rsatilmaydi)."""
    low = name.lower()
    if low == "lo" or any(marker in low for marker in VIRTUAL_MARKERS):
        return None
    if low.startswith("wl") or any(marker in low for marker in WIFI_MARKERS):
        return "wifi"
    if low.startswith(("en", "eth")) or any(marker in low for marker in LAN_MARKERS):
        return "lan"
    return "other"


def _scan_range(interface: ipaddress.IPv4Interface) -> tuple[str, str]:
    network = interface.network
    if network.prefixlen < MAX_SCAN_PREFIX:
        network = ipaddress.IPv4Interface(f"{interface.ip}/{MAX_SCAN_PREFIX}").network
    hosts = list(network.hosts())
    first = hosts[1] if network.prefixlen <= MAX_SCAN_PREFIX and len(hosts) > 2 else hosts[0]
    return str(first), str(hosts[-1])


def _usable(ip: ipaddress.IPv4Address) -> bool:
    return ip.is_private and not ip.is_loopback and not ip.is_link_local


def list_networks(addrs: Mapping[str, Iterable[Any]], stats: Mapping[str, Any]) -> list[dict[str, Any]]:
    """psutil.net_if_addrs()/net_if_stats() shaklidagi ma'lumotdan ishlaydigan IPv4 tarmoqlar ro'yxati."""
    found: list[dict[str, Any]] = []
    for name, entries in addrs.items():
        kind = classify(name)
        stat = stats.get(name)
        if kind is None or stat is None or not stat.isup:
            continue
        for entry in entries:
            if entry.family != socket.AF_INET or not entry.netmask:
                continue
            interface = ipaddress.IPv4Interface(f"{entry.address}/{entry.netmask}")
            if not _usable(interface.ip) or interface.network.prefixlen > 30:
                continue
            ip_from, ip_to = _scan_range(interface)
            found.append({"name": name, "kind": kind, "ip": str(interface.ip),
                          "network": str(interface.network), "ip_from": ip_from, "ip_to": ip_to})
    # Bir xil tarmoq ikki kartada (LAN va Wi-Fi) — kameraga qaysi biri orqali borishi noaniq.
    counts = Counter(item["network"] for item in found)
    result = [{**item, "conflict": counts[item["network"]] > 1} for item in found]
    return sorted(result, key=lambda item: (KIND_ORDER[item["kind"]], item["name"]))


def system_networks() -> list[dict[str, Any]]:
    import psutil

    return list_networks(psutil.net_if_addrs(), psutil.net_if_stats())
