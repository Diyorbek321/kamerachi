import pytest

from kamerachi.modules import (
    MODULES,
    PRESETS,
    ModuleError,
    apply_preset,
    estimate_load,
    module_states,
    set_modules,
)

EDU = {"business": "education", "sample_interval_sec": 5, "rooms": [{"id": "a"}, {"id": "b"}]}
SHOP = {
    "business": "shop",
    "sample_interval_sec": 2,
    "shop": {"sector": "shop", "cameras": [{"id": "c1", "zones": [{"kind": "post"}]},
                                           {"id": "c2", "zones": [{"kind": "door"}]}]},
}


def _ids(states):
    return {s["id"] for s in states}


def test_modules_are_filtered_by_business() -> None:
    edu, shop = _ids(module_states(EDU)), _ids(module_states(SHOP))
    assert {"faces", "posture", "badge", "zone_focus", "live", "dashboard"} <= edu
    assert {"alert_clips", "alert_photos", "after_hours"} <= shop
    assert "posture" not in shop and "alert_clips" not in edu
    assert {"autoreport", "blur"} <= edu & shop


def test_states_use_config_defaults_when_absent() -> None:
    states = {s["id"]: s for s in module_states(EDU)}
    assert states["faces"]["enabled"] is False  # FacesConfig standarti
    assert states["autoreport"]["enabled"] is True
    assert states["blur"]["enabled"] is True
    assert states["faces"]["weight"] in ("light", "medium", "heavy")
    shop = {s["id"]: s for s in module_states(SHOP)}
    assert shop["alert_clips"]["enabled"] is True


def test_set_modules_returns_new_config_without_mutating() -> None:
    raw = {**EDU, "faces": {"enabled": False, "match_threshold": 0.5}}
    updated = set_modules(raw, {"faces": True, "zone_focus": True})
    assert raw["faces"]["enabled"] is False
    assert updated["faces"] == {"enabled": True, "match_threshold": 0.5}
    assert updated["quality"]["zone_focus"] is True


def test_set_modules_dashboard_gets_token_reference() -> None:
    updated = set_modules(EDU, {"dashboard": True})
    assert updated["dashboard"]["enabled"] is True
    assert updated["dashboard"]["token"] == "${DASHBOARD_TOKEN}"
    kept = set_modules({**EDU, "dashboard": {"token": "${MY_TOKEN}"}}, {"dashboard": True})
    assert kept["dashboard"]["token"] == "${MY_TOKEN}"


def test_set_modules_shop_paths() -> None:
    updated = set_modules(SHOP, {"alert_clips": False, "after_hours": False})
    assert updated["shop"]["alert_clips"] is False
    assert updated["shop"]["after_hours_alert"] is False
    assert updated["shop"]["cameras"] == SHOP["shop"]["cameras"]


def test_set_modules_rejects_unknown_or_foreign() -> None:
    with pytest.raises(ModuleError):
        set_modules(EDU, {"nope": True})
    with pytest.raises(ModuleError):
        set_modules(EDU, {"alert_clips": True})  # do'kon moduli
    with pytest.raises(ModuleError):
        set_modules(EDU, {"faces": "ha"})


def test_presets_switch_everything_consistently() -> None:
    minimal = {s["id"]: s["enabled"] for s in module_states(apply_preset(EDU, "minimal"))}
    full = {s["id"]: s["enabled"] for s in module_states(apply_preset(EDU, "full"))}
    assert not any(v for k, v in minimal.items() if k not in PRESETS["minimal"]["education"])
    assert all(full.values())
    with pytest.raises(ModuleError):
        apply_preset(EDU, "mega")


def test_estimate_load_grows_with_modules_and_cameras() -> None:
    base = estimate_load(apply_preset(EDU, "minimal"), cores=8)
    heavy = estimate_load(apply_preset(EDU, "full"), cores=8)
    assert 0 < base["cpu_pct"] < heavy["cpu_pct"]
    assert base["ram_mb"] < heavy["ram_mb"]
    assert base["cameras"] == 2
    more = estimate_load({**apply_preset(EDU, "minimal"), "rooms": [{"id": str(i)} for i in range(10)]}, cores=8)
    assert more["cpu_pct"] > base["cpu_pct"]
    assert base["level"] == "light"


def test_estimate_load_level_heavy_on_small_cpu() -> None:
    raw = {**apply_preset(EDU, "full"), "sample_interval_sec": 1, "rooms": [{"id": str(i)} for i in range(12)]}
    assert estimate_load(raw, cores=2)["level"] == "heavy"


def test_estimate_load_shop_counts_door_cameras_faster() -> None:
    load = estimate_load(SHOP, cores=4)
    no_door = estimate_load({**SHOP, "shop": {**SHOP["shop"], "cameras": [SHOP["shop"]["cameras"][0]] * 2}}, cores=4)
    assert load["cpu_pct"] > no_door["cpu_pct"]


def test_every_module_has_text() -> None:
    for module in MODULES:
        assert module.title and module.summary and module.businesses
