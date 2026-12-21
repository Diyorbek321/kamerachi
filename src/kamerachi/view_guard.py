"""Kamera ko'rinishi nazorati: burilib ketdi (ko'rinish o'zgardi) yoki xiralashdi (linza/fokus).

Kamera burilsa zonalar noto'g'ri joyga tushadi va hisobot jimgina buziladi — shuning uchun
har kamera uchun "asos" ko'rinish eslab qolinadi va hozirgi kadr u bilan solishtiriladi.

- Ko'rinish: kichraytirilgan kadr gradientlarining korrelyatsiyasi — yorug'lik o'zgarishiga
  chidamli, lekin kamera burilsa keskin tushadi.
- Tiniqlik: Laplasian dispersiyasi / yorqinlik dispersiyasi — kontrastdan qat'i nazar.
- Qorong'i va tungi IK (oq-qora) kadrlar tekshirilmaydi: ular odatiy holat, soxta xabar bermasin.
- Odam kamerani bir lahza to'sib qo'yishi xabar emas — holat bir necha daqiqa tursa xabar beriladi.

Sof holat mashinasi: vaqt va kadr tashqaridan beriladi (testlash oson). Yengil: har kamera
`CHECK_EVERY_SEC` da bir marta, kichik kadr ustida.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from .i18n import tr
from .shop.watch import Alert

CHECK_EVERY_SEC = 30.0
MOVED_SIM = 0.35  # asos bilan o'xshashlik shundan past — boshqa ko'rinish
SIMILAR = 0.6  # shundan yuqori — o'sha ko'rinish (asos sekin yangilanadi)
MOVED_CONFIRM_SEC = 300.0
RELEARN_SEC = 3600.0  # xabardan keyin yangi ko'rinish shuncha tursa — u yangi asos (ataylab burilgan)
BLUR_RATIO = 0.35  # tiniqlik asosning shu ulushidan past — xira
SHARP_RATIO = 0.6  # shundan yuqori — yana tiniq
BLUR_CONFIRM_SEC = 600.0
REF_BLEND = 0.1  # asosni yangilash ulushi (kun davomida yorug'lik/mebel sekin o'zgaradi)
SHARP_DOWN_BLEND = 0.002  # tiniqlik pasayishiga moslashish (~4 soat) — asta xiralashish ham ushlanadi
GAP_SEC = 3 * CHECK_EVERY_SEC  # namunalar orasida shundan ko'p vaqt — hisob boshidan

DARK_MEAN = 25.0  # kulrang o'rtacha shundan past — qorong'i
FLAT_STD = 6.0  # kulrang tarqoqlik shundan past — linza yopilgan / bir xil rang
INFRARED_CHROMA = 3.0  # kanallar farqi shundan kichik — oq-qora (tungi IK) kadr

FINGERPRINT_SIZE = (64, 36)
SHARPNESS_WIDTH = 320


class NamedCamera(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def name(self) -> str: ...


def _gray(image: np.ndarray) -> np.ndarray:
    import cv2

    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image


def is_blind(image: np.ndarray) -> bool:
    """Kadr qop-qora yoki bir xil rang (linza yopilgan, burilgan devorga, chiroq o'chgan)."""
    gray = image.mean(axis=2) if image.ndim == 3 else image
    small = gray[::8, ::8]
    return float(small.mean()) < DARK_MEAN or float(small.std()) < FLAT_STD


def is_infrared(image: np.ndarray) -> bool:
    """Tungi IK rejim: kadr oq-qora (rang kanallari deyarli bir xil)."""
    if image.ndim != 3:
        return True
    small = image[::8, ::8].astype(np.int16)
    chroma = np.abs(small[..., 0] - small[..., 1]) + np.abs(small[..., 1] - small[..., 2])
    return float(chroma.mean()) < INFRARED_CHROMA


def _normalize(vector: np.ndarray) -> np.ndarray:
    centered = vector - vector.mean()
    norm = float(np.linalg.norm(centered))
    return centered / norm if norm > 0 else centered


def fingerprint(image: np.ndarray) -> np.ndarray:
    """Ko'rinish izi: kichik kadr gradient kattaligi, markazlashtirilgan va birlik uzunlikda."""
    import cv2

    small = cv2.resize(_gray(image), FINGERPRINT_SIZE, interpolation=cv2.INTER_AREA).astype(np.float32)
    gx = cv2.Sobel(small, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(small, cv2.CV_32F, 0, 1)
    return _normalize(np.hypot(gx, gy).ravel())


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Ikki iz orasidagi korrelyatsiya: 1 — bir xil, 0 va past — boshqa ko'rinish."""
    return float(np.dot(a, b))


def sharpness(image: np.ndarray) -> float:
    import cv2

    gray = _gray(image)
    height, width = gray.shape[:2]
    if width > SHARPNESS_WIDTH:
        gray = cv2.resize(gray, (SHARPNESS_WIDTH, round(height * SHARPNESS_WIDTH / width)),
                          interpolation=cv2.INTER_AREA)
    gray = gray.astype(np.float32)
    contrast = float(gray.var())
    return float(cv2.Laplacian(gray, cv2.CV_32F).var()) / contrast if contrast > 0 else 0.0


@dataclass(frozen=True)
class _View:
    ref: np.ndarray | None = None
    ref_sharp: float = 0.0
    last_check: float | None = None
    moved_since: float | None = None
    moved_alerted_at: float | None = None
    blur_since: float | None = None
    blur_alerted_at: float | None = None


class ViewWatch:
    """Har kamera uchun: burilish va xiralik. Har biri bir marta xabar beradi va tiklanganda yana bir marta.

    Burilish birinchi tekshiriladi: xira kadr ham asosga o'xshab qoladi (o'xshashlik baland), burilgan
    kadr esa — yo'q. Shuning uchun devorga burilgan (va tiniqligi tushgan) kamera "burilgan" deb xabar beradi.
    Holat faqat ketma-ket namunalarda hisoblanadi: oraliqda tanaffus (uzilish, qorong'i) bo'lsa — boshidan.
    """

    def __init__(self) -> None:
        self._state: dict[str, _View] = {}

    def observe(self, camera: NamedCamera, ts: float, image: np.ndarray | None) -> tuple[Alert, ...]:
        state = self._state.get(camera.id, _View())
        if image is None or (state.last_check is not None and ts - state.last_check < CHECK_EVERY_SEC):
            return ()
        if state.last_check is not None and ts - state.last_check > GAP_SEC:
            state = dataclasses.replace(state, moved_since=None, blur_since=None)
        state = dataclasses.replace(state, last_check=ts)
        if is_blind(image) or is_infrared(image):
            self._state[camera.id] = dataclasses.replace(state, moved_since=None, blur_since=None)
            return ()
        fp, sharp = fingerprint(image), sharpness(image)
        if state.ref is None or state.ref_sharp <= 0:
            self._state[camera.id] = dataclasses.replace(state, ref=fp, ref_sharp=sharp)
            return ()
        sim = similarity(state.ref, fp)
        if sim < MOVED_SIM:
            state, alerts = _moved(camera, dataclasses.replace(state, blur_since=None), ts, fp, sharp)
        else:
            state, alerts = _same_view(camera, state, ts, sim)
            state, blur = _check_blur(camera, state, ts, sharp)
            alerts += blur
            if sim >= SIMILAR and state.blur_since is None and state.blur_alerted_at is None:
                state = _learn(state, fp, sharp)
        self._state[camera.id] = state
        return tuple(alerts)


def _moved(
    camera: NamedCamera, state: _View, ts: float, fp: np.ndarray, sharp: float
) -> tuple[_View, list[Alert]]:
    since = state.moved_since if state.moved_since is not None else ts
    if state.moved_alerted_at is None:
        if ts - since < MOVED_CONFIRM_SEC:
            return dataclasses.replace(state, moved_since=since), []
        text = tr("📐 {camera}: kamera burilgan yoki ko'rinishi o'zgargan — zonalarni panelda tekshiring",
                  camera=camera.name)
        return dataclasses.replace(state, moved_since=since, moved_alerted_at=ts), [
            Alert(camera.id, "", "camera_moved", text, ts)]
    if ts - state.moved_alerted_at >= RELEARN_SEC:
        # Uzoq turgan yangi ko'rinish — ataylab burilgan: endi shu asos (xabarsiz).
        return _View(ref=fp, ref_sharp=sharp, last_check=state.last_check), []
    return dataclasses.replace(state, moved_since=since), []


def _same_view(camera: NamedCamera, state: _View, ts: float, sim: float) -> tuple[_View, list[Alert]]:
    """O'xshashlik past emas: burilish hisobi to'xtaydi; to'liq o'xshasa — "joyiga qaytdi"."""
    if state.moved_alerted_at is None or sim < SIMILAR:
        return dataclasses.replace(state, moved_since=None), []
    text = tr("✅ {camera}: kamera ko'rinishi joyiga qaytdi", camera=camera.name)
    return dataclasses.replace(state, moved_since=None, moved_alerted_at=None), [
        Alert(camera.id, "", "camera_view_ok", text, ts)]


def _check_blur(camera: NamedCamera, state: _View, ts: float, sharp: float) -> tuple[_View, list[Alert]]:
    ratio = sharp / state.ref_sharp
    if ratio < BLUR_RATIO:
        since = state.blur_since if state.blur_since is not None else ts
        if state.blur_alerted_at is None and ts - since >= BLUR_CONFIRM_SEC:
            text = tr("🌫 {camera}: kadr xira — linzani arting yoki fokusni tekshiring", camera=camera.name)
            return dataclasses.replace(state, blur_since=since, blur_alerted_at=ts), [
                Alert(camera.id, "", "camera_blurry", text, ts)]
        if state.blur_alerted_at is not None and ts - state.blur_alerted_at >= RELEARN_SEC:
            # Uzoq turgan xiralik — shu kamera sifati: endi shu asos (xabarsiz, qayta-qayta yozmaslik uchun).
            return dataclasses.replace(state, ref_sharp=sharp, blur_since=None, blur_alerted_at=None), []
        return dataclasses.replace(state, blur_since=since), []
    if state.blur_alerted_at is not None and ratio < SHARP_RATIO:
        return dataclasses.replace(state, blur_since=None), []  # hali to'liq tiklanmadi
    alerts = [Alert(camera.id, "", "camera_sharp", tr("✅ {camera}: kadr yana tiniq", camera=camera.name), ts)] \
        if state.blur_alerted_at is not None else []
    return dataclasses.replace(state, blur_since=None, blur_alerted_at=None), alerts


def _learn(state: _View, fp: np.ndarray, sharp: float) -> _View:
    """Asosni sekin yangilash. Tiniqlik pastga juda sekin siljiydi — chang/fokus asta buzilishi ham ushlansin."""
    assert state.ref is not None
    ref = _normalize((1 - REF_BLEND) * state.ref + REF_BLEND * fp)
    blend = REF_BLEND if sharp > state.ref_sharp else SHARP_DOWN_BLEND
    return dataclasses.replace(state, ref=ref, ref_sharp=(1 - blend) * state.ref_sharp + blend * sharp)
