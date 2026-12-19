import ast
import re
import threading
from pathlib import Path

from kamerachi.agent_rules import CATEGORY_LABELS
from kamerachi.bot import HELP, CommandBot, Reply
from kamerachi.i18n import bound, language, tr, use_language
from kamerachi.i18n_ru import RU
from kamerachi.shop.period import WEEKDAYS
from kamerachi.shop.report import NO_DATA
from kamerachi.shop.sectors import SECTORS

SRC = Path(__file__).resolve().parents[1] / "src" / "kamerachi"
FIELD = re.compile(r"{(\w*)")


def literal_keys() -> set[str]:
    keys = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args
                    and isinstance(node.args[0], ast.Constant)):
                keys.add(node.args[0].value)
    return keys


def test_every_message_has_russian_with_same_fields() -> None:
    dynamic = {HELP, NO_DATA, "haftalik hisobot", "oylik hisobot", *WEEKDAYS, *CATEGORY_LABELS.values()}
    dynamic |= {s.worker for s in SECTORS.values()} | {s.present_label for s in SECTORS.values()}
    keys = literal_keys() | dynamic
    assert len(keys) > 90
    assert sorted(keys - RU.keys()) == []
    for key, value in RU.items():
        assert sorted(FIELD.findall(key)) == sorted(FIELD.findall(value)), key
        assert not re.search(r"[ʻ']\w|\b(daqiqa|kishi|soat|yo'q)\b", value), value  # o'zbekcha qolib ketmasin


def test_tr_language_and_threads() -> None:
    assert tr("{m} daq", m=5) == "5 daq"
    use_language("ru")
    try:
        assert tr("{m} daq", m=5) == "5 мин" and tr("tarjimasi yo'q {x}", x=1) == "tarjimasi yo'q 1"
        seen = []
        thread = threading.Thread(target=lambda: seen.append(language()))
        thread.start(), thread.join()
        assert seen == ["uz"]  # yangi oqim meros olmaydi — dashboard o'zbekcha qoladi
        thread = threading.Thread(target=bound("ru", lambda: seen.append(tr("ochiq"))))
        thread.start(), thread.join()
        assert seen[-1] == "открыто"
        use_language("de")
        assert language() == "uz"
    finally:
        use_language("uz")


def test_bot_english_aliases_and_russian_help() -> None:
    sent = []
    bot = CommandBot("1", {"hozir": lambda: [Reply("ok")]}, lambda text, photo: sent.append(text), clock=lambda: 0.0)
    use_language("ru")
    try:
        bot.handle({"message": {"chat": {"id": 1}, "text": "/now"}})
        bot.handle({"message": {"chat": {"id": 1}, "text": "/help"}})
        bot.handle({"message": {"chat": {"id": 1}, "text": "/xyz"}})
    finally:
        use_language("uz")
    assert sent[0] == "ok" and sent[1].startswith("Команды Kamerachi") and sent[2].startswith("Неизвестная команда: /xyz")
