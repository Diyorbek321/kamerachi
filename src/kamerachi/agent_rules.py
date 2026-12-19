"""Sinf kompyuteridagi faol oynani toifaga ajratish: prezentatsiya, video, hujjat..."""

from __future__ import annotations

from typing import Literal

Category = Literal["presentation", "video", "document", "browser", "other", "idle"]

MATERIAL_CATEGORIES: tuple[Category, ...] = ("presentation", "video", "document")

CATEGORY_LABELS: dict[str, str] = {
    "presentation": "Prezentatsiya",
    "video": "Video",
    "document": "Hujjat/PDF",
    "browser": "Brauzer",
    "other": "Boshqa dastur",
    "idle": "Ekran qulf/bo'sh",
}

_IDLE_PROCESSES = frozenset({"lockapp.exe", "logonui.exe"})

# Sarlavha bo'yicha qoidalar birinchi tekshiriladi: brauzerda YouTube — video,
# brauzerda Google Slides — prezentatsiya.
_TITLE_RULES: tuple[tuple[Category, tuple[str, ...]], ...] = (
    ("presentation", ("powerpoint", "google slides", "презентация", "impress", ".pptx", ".ppt ")),
    ("video", ("youtube", "vimeo", "rutube", ".mp4", ".mkv", ".avi", ".mov")),
    ("document", (".pdf", "google docs", "acrobat")),
)

_PROCESS_RULES: tuple[tuple[Category, frozenset[str]], ...] = (
    ("presentation", frozenset({"powerpnt.exe", "wpp.exe", "pptview.exe"})),
    ("video", frozenset({
        "vlc.exe", "wmplayer.exe", "mpc-hc.exe", "mpc-hc64.exe", "potplayermini.exe",
        "potplayermini64.exe", "video.ui.exe", "kmplayer.exe",
    })),
    ("document", frozenset({
        "acrord32.exe", "acrobat.exe", "sumatrapdf.exe", "foxitpdfreader.exe", "winword.exe", "wps.exe",
    })),
    ("browser", frozenset({"chrome.exe", "msedge.exe", "firefox.exe", "browser.exe", "opera.exe", "brave.exe"})),
)


def classify(process: str, title: str) -> Category:
    proc = process.strip().lower()
    text = title.strip().lower()
    if (not proc and not text) or proc in _IDLE_PROCESSES:
        return "idle"
    for category, keywords in _TITLE_RULES:
        if any(keyword in text for keyword in keywords):
            return category
    for category, processes in _PROCESS_RULES:
        if proc in processes:
            return category
    return "other"
