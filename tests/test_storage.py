from pathlib import Path

from kamerachi.storage import AgentSample, PresenceSample, Storage


def test_roundtrip_and_range_filter(tmp_path: Path) -> None:
    with Storage(tmp_path / "sub" / "db.sqlite") as storage:
        for ts in (10.0, 20.0, 30.0):
            storage.add_presence(PresenceSample("room-101", ts, 5, 1))
        storage.add_presence(PresenceSample("room-102", 20.0, 3, 0))
        storage.add_agent(AgentSample("room-101", 15.0, "vlc.exe", "a.mp4", "video"))

        assert [s.ts for s in storage.presence_between("room-101", 10, 30)] == [10.0, 20.0]
        assert storage.agent_between("room-101", 0, 100) == (
            AgentSample("room-101", 15.0, "vlc.exe", "a.mp4", "video"),
        )
        assert storage.agent_between("room-102", 0, 100) == ()


def test_data_persists_between_connections(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite"
    with Storage(path) as storage:
        storage.add_presence(PresenceSample("r", 1.0, 1, 1))
    with Storage(path) as storage:
        assert len(storage.presence_between("r", 0, 10)) == 1


def test_prune_before(tmp_path: Path) -> None:
    with Storage(tmp_path / "db.sqlite") as storage:
        storage.add_presence(PresenceSample("r", 1.0, 1, 1))
        storage.add_presence(PresenceSample("r", 100.0, 1, 1))
        storage.add_agent(AgentSample("r", 1.0, "p", "t", "other"))
        assert storage.prune_before(50.0) == 2
        assert [s.ts for s in storage.presence_between("r", 0, 1000)] == [100.0]


def test_posture_roundtrip(tmp_path: Path) -> None:
    with Storage(tmp_path / "db.sqlite") as storage:
        storage.add_presence(PresenceSample("r", 1.0, 1, 1, "A", 0.8, "standing"))
        assert storage.presence_between("r", 0, 10)[0].posture == "standing"


def test_zone_counts_roundtrip_and_prune() -> None:
    from kamerachi.storage import ZoneSample

    with Storage(":memory:") as storage:
        storage.add_zone_counts("kassa-cam", 10.0, {"kassa": 1, "navbat": 3})
        storage.add_zone_counts("kassa-cam", 20.0, {"kassa": 0, "navbat": 2})
        assert storage.zone_between("kassa-cam", "navbat", 0, 100) == (
            ZoneSample("kassa-cam", "navbat", 10.0, 3),
            ZoneSample("kassa-cam", "navbat", 20.0, 2),
        )
        assert storage.zone_between("kassa-cam", "kassa", 15, 100) == (ZoneSample("kassa-cam", "kassa", 20.0, 0),)
        assert storage.prune_before(15.0) == 2
        assert len(storage.zone_between("kassa-cam", "kassa", 0, 100)) == 1
