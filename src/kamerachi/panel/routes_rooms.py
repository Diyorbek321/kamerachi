"""Kameralar: ro'yxat, qo'shish/tahrirlash/o'chirish, tekshirish, surat, zona, tarmoqdan qidirish."""

from __future__ import annotations

import base64
from typing import Any, Literal
from urllib.parse import quote

from fastapi import FastAPI
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..config import expand_env
from .business import business_of, camera_url, find_camera, upsert_camera
from .cameras import grab_frame, scan_work, to_jpeg
from .context import PanelContext, envelope, fail
from .rooms import (
    CameraAddress,
    RoomError,
    build_url,
    delete_room,
    find_room,
    list_rooms,
    live_url,
    parse_url,
    password_var,
    set_zone,
    upsert_room,
    validate_address,
)

MAX_CAMERA_PASSWORD = 128


class AddressIn(BaseModel):
    kind: Literal["rtsp", "snapshot", "custom"] = "rtsp"
    host: str = Field(default="", max_length=253)
    user: str = Field(default="admin", max_length=64)
    port: int = Field(default=554, ge=1, le=65535)
    stream_id: int = Field(default=101, ge=1, le=99999)
    password: str = Field(default="", max_length=MAX_CAMERA_PASSWORD)
    raw: str = Field(default="", max_length=1000)

    def address(self, var: str) -> CameraAddress:
        return CameraAddress(self.kind, self.host.strip(), self.user.strip(), self.port, self.stream_id, var,
                             self.raw.strip())


class RoomIn(AddressIn):
    id: str = Field(max_length=32)
    name: str = Field(max_length=64)


class TestIn(AddressIn):
    room_id: str | None = Field(default=None, max_length=32)


class ZoneIn(BaseModel):
    zone: list[tuple[float, float]] = Field(min_length=3, max_length=32)


class ScanIn(BaseModel):
    mode: Literal["ip", "nvr"] = "ip"
    ip_from: str = Field(default="", max_length=15)
    ip_to: str = Field(default="", max_length=15)
    host: str = Field(default="", max_length=253)
    channels: str = Field(default="1-16", pattern=r"^\d{1,3}(-\d{1,3})?$")
    user: str = Field(default="admin", pattern=r"^[A-Za-z0-9._-]{1,64}$")
    password: str = Field(default="", max_length=MAX_CAMERA_PASSWORD)
    port: int = Field(default=554, ge=1, le=65535)


class ScanAddIn(BaseModel):
    id: str = Field(max_length=32)
    name: str = Field(max_length=64)
    snapshot: bool = False


def room_view(room: dict[str, Any], env: dict[str, str]) -> dict[str, Any]:
    address = parse_url(str(room.get("camera_url", "")))
    return {
        "id": room.get("id"),
        "name": room.get("name"),
        "kind": address.kind,
        "host": address.host,
        "user": address.user,
        "port": address.port,
        "stream_id": address.stream_id,
        "raw": address.raw if address.kind == "custom" else "",
        "password_var": address.password_var,
        "password_set": bool(env.get(address.password_var)) if address.password_var else None,
        "teacher_zone": room.get("teacher_zone"),
        "zones": room.get("zones"),
    }


def _store_password(ctx: PanelContext, var: str, password: str) -> None:
    # URL ichiga qo'yiladi — "@", "#", "/" manzilni buzmasligi uchun kodlab saqlaymiz.
    ctx.env_file.update({var: quote(password, safe="")})


def _jpeg_response(data: bytes) -> Response:
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


def resolve_url(ctx: PanelContext, body: RoomIn, existing_url: Any) -> tuple[str, str]:
    """Formadan config uchun manzil va parol o'zgaruvchisi. Tahrirda eski parol havolasi saqlanadi."""
    try:
        var = ""
        if body.kind != "custom":
            existing = parse_url(str(existing_url)) if existing_url else None
            var = existing.password_var if existing and existing.password_var else password_var(body.id)
            if not body.password and not ctx.config_file.env().get(var):
                raise RoomError("Kamera parolini kiriting")
        return build_url(body.address(var)), var
    except RoomError as exc:
        raise fail(422, str(exc)) from exc


def commit(ctx: PanelContext, updated: dict[str, Any], body: RoomIn, var: str, old_id: str | None) -> None:
    if body.password and var:
        _store_password(ctx, var, body.password)
    ctx.save(updated)
    ctx.snapshots.pop(old_id or body.id, None)


def mount_rooms(app: FastAPI, ctx: PanelContext) -> None:
    @app.get("/api/rooms")
    def rooms() -> dict[str, Any]:
        env = ctx.config_file.env()
        return envelope([room_view(room, env) for room in list_rooms(ctx.raw())])

    def save_room(body: RoomIn, old_id: str | None) -> dict[str, Any]:
        raw = ctx.raw()
        try:
            existing = find_room(raw, old_id).get("camera_url") if old_id else None
        except RoomError as exc:
            raise fail(404, str(exc)) from exc
        url, var = resolve_url(ctx, body, existing)
        try:
            updated = upsert_room(raw, body.id, body.name, url, old_id)
        except RoomError as exc:
            raise fail(422, str(exc)) from exc
        commit(ctx, updated, body, var, old_id)
        return envelope(room_view(find_room(updated, body.id), ctx.config_file.env()))

    @app.post("/api/rooms")
    def add_room(body: RoomIn) -> dict[str, Any]:
        return save_room(body, None)

    @app.put("/api/rooms/{room_id}")
    def edit_room(room_id: str, body: RoomIn) -> dict[str, Any]:
        return save_room(body, room_id)

    @app.delete("/api/rooms/{room_id}")
    def remove_room(room_id: str) -> dict[str, Any]:
        try:
            updated = delete_room(ctx.raw(), room_id)
        except RoomError as exc:
            raise fail(404, str(exc)) from exc
        ctx.save(updated)
        ctx.snapshots.pop(room_id, None)
        return envelope({"deleted": room_id})

    @app.put("/api/rooms/{room_id}/zone")
    def zone(room_id: str, body: ZoneIn) -> dict[str, Any]:
        try:
            updated = set_zone(ctx.raw(), room_id, body.zone)
        except RoomError as exc:
            raise fail(422, str(exc)) from exc
        ctx.save(updated)
        return envelope({"teacher_zone": find_room(updated, room_id)["teacher_zone"]})

    def grab_jpeg(url: str) -> tuple[bytes, int, int]:
        image = grab_frame(ctx.opener, url)
        if image is None:
            raise fail(502, "Kameradan kadr olinmadi: IP, login/parol, kanalni tekshiring")
        height, width = image.shape[:2]
        return to_jpeg(image), width, height

    @app.get("/api/rooms/{room_id}/snapshot")
    def snapshot(room_id: str, fresh: bool = False) -> Response:
        if not fresh and room_id in ctx.snapshots:
            return _jpeg_response(ctx.snapshots[room_id])
        try:
            stored_url = camera_url(ctx.raw(), room_id)
        except RoomError as exc:
            raise fail(404, str(exc)) from exc
        try:
            url = expand_env(stored_url, ctx.config_file.env())
        except ValueError as exc:
            raise fail(409, "Kamera paroli saqlanmagan — xonani tahrirlab parolni kiriting") from exc
        jpeg, _, _ = grab_jpeg(url)
        ctx.snapshots[room_id] = jpeg
        return _jpeg_response(jpeg)

    @app.post("/api/camera/test")
    def test_camera(body: TestIn) -> dict[str, Any]:
        password = body.password
        if not password and body.kind != "custom" and body.room_id:
            try:
                existing = parse_url(camera_url(ctx.raw(), body.room_id))
            except RoomError:
                existing = None
            stored = ctx.config_file.env().get(existing.password_var, "") if existing else ""
            from urllib.parse import unquote

            password = unquote(stored)
        try:
            address = body.address("")
            validate_address(address)
            url = live_url(address, password)
            if body.kind == "custom":
                url = expand_env(url, ctx.config_file.env())
        except (RoomError, ValueError) as exc:
            raise fail(422, str(exc)) from exc
        jpeg, width, height = grab_jpeg(url)
        return envelope({
            "width": width, "height": height,
            "image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode(),
            "face_ready": width >= 2560,
        })

    _mount_scan(app, ctx)


def _private_ip(value: str) -> bool:
    import ipaddress

    try:
        ip = ipaddress.IPv4Address(value.strip())
    except ValueError:
        return False
    return ip.is_private and not ip.is_loopback and not ip.is_link_local


def _check_local(body: ScanIn) -> None:
    """Qidiruv faqat lokal tarmoqda: parol begona/internet manzillarga yuborilmasin."""
    addresses = (body.host,) if body.mode == "nvr" else (body.ip_from, body.ip_to)
    if not all(_private_ip(a) for a in addresses):
        raise fail(422, "Faqat lokal tarmoq IP manzillari (192.168.x.x, 10.x.x.x, 172.16-31.x.x)")


def _mount_scan(app: FastAPI, ctx: PanelContext) -> None:
    @app.get("/api/networks")
    def networks() -> dict[str, Any]:
        """Kompyuterning LAN/Wi-Fi tarmoqlari — qidiruv oralig'ini to'ldirish uchun."""
        return envelope(ctx.networks())

    @app.post("/api/scan")
    def start_scan(body: ScanIn) -> dict[str, Any]:
        if not body.password:
            raise fail(422, "Kamera parolini kiriting")
        if body.mode == "ip" and not (body.ip_from and body.ip_to):
            raise fail(422, "Boshlang'ich va oxirgi IP ni kiriting")
        if body.mode == "nvr" and not body.host:
            raise fail(422, "NVR IP manzilini kiriting")
        _check_local(body)
        work = scan_work(ctx.opener, body.mode, body.user, body.password, ip_from=body.ip_from,
                         ip_to=body.ip_to, host=body.host, channels=body.channels, port=body.port)
        if not ctx.scan.start(work, body.user):
            raise fail(409, "Qidiruv allaqachon ketyapti")
        ctx.scan_password = body.password
        return envelope(ctx.scan.snapshot())

    @app.get("/api/scan")
    def scan_state() -> dict[str, Any]:
        return envelope(ctx.scan.snapshot())

    @app.get("/api/scan/{index}.jpg")
    def scan_image(index: int) -> Response:
        data = ctx.scan.image(index)
        if data is None:
            raise fail(404, "topilmadi")
        return _jpeg_response(data)

    @app.post("/api/scan/{index}/add")
    def scan_add(index: int, body: ScanAddIn) -> dict[str, Any]:
        found = ctx.scan.snapshot()["found"]
        if not 0 <= index < len(found) or not ctx.scan_password:
            raise fail(404, "Qidiruv natijasi topilmadi — qayta qidiring")
        camera = found[index]
        var = password_var(body.id)
        kind = "snapshot" if body.snapshot else "rtsp"
        address = CameraAddress(kind, camera["host"], ctx.scan.user, 80 if body.snapshot else 554,
                                camera["stream_id"], var)
        raw = ctx.raw()
        education = business_of(raw) == "education"
        try:
            add = upsert_room if education else upsert_camera
            updated = add(raw, body.id, body.name, build_url(address))
        except RoomError as exc:
            raise fail(422, str(exc)) from exc
        _store_password(ctx, var, ctx.scan_password)
        ctx.save(updated)
        image = ctx.scan.image(index)
        if image:
            ctx.snapshots[body.id] = image
        entry = find_room(updated, body.id) if education else find_camera(updated, body.id)
        return envelope(room_view(entry, ctx.config_file.env()))
