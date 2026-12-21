"""Rahbar dashboardi (server tomonda HTML). Barcha matn `html.escape` orqali chiqadi.

O'chirilgan modul (tik turish, bedjik, kompyuter agenti) ustuni ko'rsatilmaydi —
`features` lug'ati `edu_report.features(config)` dan keladi; berilmasa hammasi ko'rinadi.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from html import escape

from .analyzer import LessonReport
from .scoring import CRITERIA_LABELS, LessonScore, TeacherRating

STYLE = """
:root{color-scheme:light;--bg:#f4f6fb;--card:#fff;--card-2:#f7f9fc;--fg:#0f172a;--muted:#64748b;--line:#e3e8f0;
--accent:#2456d3;--accent-soft:#e9f0ff;--good:#12753a;--good-bg:#e6f6ec;--mid:#9a5400;--mid-bg:#fff3dc;
--bad:#b42318;--bad-bg:#fdecea;--shadow:0 1px 2px rgba(15,23,42,.05),0 2px 8px rgba(15,23,42,.04)}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0c1017;--card:#141a24;--card-2:#19212d;--fg:#e6eaf1;
--muted:#97a2b3;--line:#263041;--accent:#6d9bff;--accent-soft:#1b2a4a;--good:#4ade80;--good-bg:#12301f;--mid:#fbbf24;
--mid-bg:#33270c;--bad:#f87171;--bad-bg:#3a1517;--shadow:none}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14.5px/1.5 "Inter","Segoe UI",system-ui,-apple-system,sans-serif;
-webkit-font-smoothing:antialiased}
a{color:var(--accent)}
.top{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--card) 88%,transparent);backdrop-filter:blur(8px);
border-bottom:1px solid var(--line)}
.top-in{max-width:1280px;margin:auto;padding:10px 24px;display:flex;align-items:center;gap:20px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:16px;color:var(--fg);text-decoration:none}
.brand small{display:block;font-weight:500;font-size:12px;color:var(--muted)}
.logo{width:32px;height:32px;border-radius:9px;background:linear-gradient(135deg,#4f7cff,#2456d3);position:relative;
box-shadow:0 4px 12px rgba(36,86,211,.35);flex:none}
.logo:before{content:"";position:absolute;inset:8px 6px;border:2px solid #fff;border-radius:4px}
.logo:after{content:"";position:absolute;width:7px;height:7px;border-radius:50%;background:#fff;top:12.5px;left:12.5px}
nav{display:flex;gap:4px;background:var(--card-2);border:1px solid var(--line);border-radius:10px;padding:3px}
nav a{color:var(--muted);text-decoration:none;padding:5px 14px;border-radius:7px;font-weight:500}
nav a.on{background:var(--card);color:var(--fg);font-weight:600;box-shadow:var(--shadow)}
.top form{margin-left:auto}
.ghost{background:transparent;color:var(--muted);border:1px solid var(--line)}
main{max-width:1280px;margin:auto;padding:24px 24px 56px}
.head{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:18px}
.head h1{font-size:24px;margin:0;letter-spacing:-.02em}.head p{margin:2px 0 0;color:var(--muted)}
.picker{display:flex;gap:4px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:10px;
padding:4px;box-shadow:var(--shadow)}
.picker a{display:grid;place-items:center;width:32px;height:32px;border-radius:7px;text-decoration:none;color:var(--fg)}
.picker a:hover{background:var(--card-2)}
input,button,select{font:inherit;padding:6px 10px;border:1px solid var(--line);border-radius:8px;background:var(--card);
color:var(--fg);min-height:34px}
.picker input,.picker select{border-color:transparent}
button{background:var(--accent);color:#fff;border:0;cursor:pointer;font-weight:600;padding:6px 14px}
button.ghost{background:transparent;color:var(--muted);border:1px solid var(--line);font-weight:500}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:18px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;box-shadow:var(--shadow);
display:flex;justify-content:space-between;align-items:center;gap:12px}
.tile span{color:var(--muted);font-size:13px;font-weight:500}
.tile div.v{font-size:28px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums;line-height:1.2}
.tile .dot{width:38px;height:38px;border-radius:11px;display:grid;place-items:center;font-size:18px;flex:none;
background:var(--accent-soft)}
.tile.warn .dot{background:var(--bad-bg)}
.ring{--c:var(--muted);width:58px;height:58px;border-radius:50%;display:grid;place-items:center;flex:none;font-weight:700;
font-size:17px;background:radial-gradient(closest-side,var(--card) 74%,transparent 75%),
conic-gradient(var(--c) calc(var(--p)*1%),var(--line) 0)}
.ring.good{--c:var(--good)}.ring.mid{--c:var(--mid)}.ring.bad{--c:var(--bad)}
.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow)}
table{border-collapse:collapse;width:100%}
th,td{padding:11px 14px;text-align:left;border-bottom:1px solid var(--line);vertical-align:middle;white-space:nowrap}
th{font-size:11.5px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.05em;background:var(--card-2)}
tbody tr:hover td{background:color-mix(in srgb,var(--accent-soft) 40%,transparent)}
tr:last-child td{border-bottom:0}.num{text-align:right;font-variant-numeric:tabular-nums}
td.time{font-weight:600;font-variant-numeric:tabular-nums}td .sub{color:var(--muted);font-size:12.5px}
td.alerts{white-space:normal;min-width:240px}
.alert{display:inline-block;background:var(--bad-bg);color:var(--bad);border-radius:6px;padding:1px 8px;margin:1px 0;
font-size:12.5px;font-weight:500}
.okmark{color:var(--good);font-weight:700}
.score{display:inline-block;min-width:44px;text-align:center;padding:2px 10px;border-radius:999px;font-weight:700;
font-variant-numeric:tabular-nums}
.s-good{background:var(--good-bg);color:var(--good)}.s-mid{background:var(--mid-bg);color:var(--mid)}
.s-bad{background:var(--bad-bg);color:var(--bad)}.s-none{background:var(--card-2);color:var(--muted)}
.muted{color:var(--muted)}
.bar{height:6px;background:var(--card-2);border:1px solid var(--line);border-radius:99px;min-width:110px;overflow:hidden}
.bar i{display:block;height:100%;border-radius:99px;background:var(--accent)}
.bar i.good{background:var(--good)}.bar i.mid{background:var(--mid)}.bar i.bad{background:var(--bad)}
.tile .v .score{font-size:14px;font-weight:600}
.podium{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-bottom:18px}
.place{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;box-shadow:var(--shadow);
display:flex;align-items:center;gap:14px}
.place .medal{font-size:28px}.place b{display:block;font-size:15px}.place .ring{margin-left:auto}
.empty{background:var(--card);border:1px dashed var(--line);border-radius:14px;padding:36px;text-align:center;color:var(--muted)}
.note{color:var(--muted);font-size:13px;margin-top:14px}
.err{background:var(--bad-bg);color:var(--bad);padding:10px 14px;border-radius:10px;margin:0 0 16px}
.login{max-width:380px;margin:14vh auto;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:28px;
box-shadow:0 12px 32px rgba(15,23,42,.12);display:grid;gap:12px}
.login h2{display:flex;align-items:center;gap:10px;margin:0}.login p{margin:0}.login input{width:100%}
.login button{min-height:40px}
@media (max-width:640px){main{padding:16px 12px 40px}.top-in{padding:8px 12px;gap:10px}.head h1{font-size:20px}}
"""

Scorer = Callable[[LessonReport], LessonScore | None]
Features = Mapping[str, bool] | None

# Ustun -> qaysi modulga bog'liq (None — doim ko'rinadi).
_FEATURE_COLUMNS = {"standing": "standing", "badge": "badge", "material": "material"}


def _shown(features: Features, key: str) -> bool:
    return features is None or features.get(_FEATURE_COLUMNS.get(key, ""), True) is not False


def _page(title: str, body: str, active: str = "") -> str:
    nav = "".join(
        f'<a href="{href}" class="{"on" if key == active else ""}">{label}</a>'
        for key, href, label in (
            ("day", "/dashboard", "Kunlik"),
            ("rating", "/dashboard/rating", "Reyting"),
        )
    )
    head = (
        '<header class="top"><div class="top-in">'
        '<a class="brand" href="/dashboard"><span class="logo"></span><span>Kamerachi<small>Rahbar paneli</small></span></a>'
        f"<nav>{nav}</nav>"
        '<form method="post" action="/logout"><button class="ghost" type="submit">Chiqish</button></form>'
        "</div></header>"
        if active
        else ""
    )
    return (
        '<!doctype html><html lang="uz"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)} · Kamerachi</title><style>{STYLE}</style></head>"
        f"<body>{head}<main>{body}</main></body></html>"
    )


def _kind(value: float) -> str:
    return "good" if value >= 80 else "mid" if value >= 60 else "bad"


def _score_badge(value: float | None) -> str:
    if value is None:
        return '<span class="score s-none" title="Kamera ma\'lumoti yo\'q — baholanmadi">—</span>'
    return f'<span class="score s-{_kind(value)}">{value:.0f}</span>'


def _ring(value: float | None) -> str:
    if value is None:
        return '<div class="ring" style="--p:0">—</div>'
    return f'<div class="ring {_kind(value)}" style="--p:{max(0, min(100, value)):.0f}">{value:.0f}</div>'


def _pct(value: float | None) -> str:
    return '<span class="muted">—</span>' if value is None else f"{value:.0f}%"


def _counted(value: float | None, counted: bool) -> str:
    """Namuna kam bo'lsa — foiz xira ko'rsatiladi va bahoga kirmaydi."""
    if value is None or counted:
        return _pct(value)
    return f'<span class="muted" title="Namuna kam — bahoga kirmadi">{value:.0f}%*</span>'


def _min(value: int | None) -> str:
    if value is None:
        return '<span class="muted">—</span>'
    return "0" if value == 0 else f"{value} daq"


def _tile(label: str, value: str, icon: str = "", warn: bool = False) -> str:
    dot = f'<div class="dot">{icon}</div>' if icon else ""
    return (
        f'<div class="tile{" warn" if warn else ""}"><div><span>{escape(label)}</span>'
        f'<div class="v">{value}</div></div>{dot}</div>'
    )


_VERDICT = {"good": "Yaxshi", "mid": "O'rtacha", "bad": "E'tibor kerak"}


def _score_tile(label: str, value: float | None) -> str:
    verdict = "Baholanmadi" if value is None else _VERDICT[_kind(value)]
    kind = "none" if value is None else _kind(value)
    return (
        f'<div class="tile"><div><span>{escape(label)}</span>'
        f'<div class="v"><span class="score s-{kind}">{escape(verdict)}</span></div></div>{_ring(value)}</div>'
    )


def _notice(notice: str) -> str:
    return f'<p class="err">{escape(notice)}</p>' if notice else ""


def render_login(error: bool = False) -> str:
    message = '<p class="err">Token noto\'g\'ri</p>' if error else ""
    body = (
        '<form class="login" method="post" action="/login">'
        '<h2><span class="logo"></span>Kamerachi</h2><p class="muted">Dashboard tokenini kiriting</p>'
        f'{message}<input type="password" name="token" autocomplete="current-password" '
        'required autofocus><button type="submit">Kirish</button></form>'
    )
    return _page("Kirish", body)


def _lesson_row(report: LessonReport, room_name: str, score: LessonScore | None, features: Features) -> str:
    lesson = report.lesson
    measured = {name for name, _ in score.parts} if score else set()
    material = (
        '<span class="muted">—</span>'
        if report.agent_minutes == 0
        else f"{round(100 * report.material_minutes / report.total_minutes)}%"
    )
    parts = (
        " · ".join(f"{CRITERIA_LABELS[n]} {round(100 * v)}" for n, v in score.parts) if score else ""
    )
    alerts = "<br>".join(f'<span class="alert">{escape(a)}</span>' for a in report.alerts) or '<span class="okmark">✓</span>'
    group = f'<div class="sub">{escape(lesson.group)}</div>' if lesson.group else ""
    optional = {
        "standing": f'<td class="num">{_counted(report.standing_pct, "standing" in measured)}</td>',
        "badge": f'<td class="num">{_counted(report.badge_pct, "badge" in measured)}</td>',
        "material": f'<td class="num">{material}</td>',
    }
    extra = "".join(cell for key, cell in optional.items() if _shown(features, key))
    return (
        f'<tr><td class="time">{lesson.start:%H:%M}–{lesson.end:%H:%M}</td><td>{escape(room_name)}</td>'
        f"<td>{escape(lesson.teacher)}{group}</td>"
        f'<td class="num">{_min(report.late_min)}</td><td class="num">{_min(report.early_leave_min)}</td>'
        f'<td class="num">{_pct(report.presence_pct)}</td>{extra}'
        f'<td title="{escape(parts)}">{_score_badge(score.total if score else None)}</td>'
        f'<td class="alerts">{alerts}</td></tr>'
    )


def _lesson_head(features: Features) -> str:
    optional = {"standing": "Tik turib", "badge": "Bedjik", "material": "Material"}
    extra = "".join(f'<th class="num">{label}</th>' for key, label in optional.items() if _shown(features, key))
    return (
        '<tr><th>Vaqt</th><th>Xona</th><th>O\'qituvchi</th>'
        '<th class="num">Kechikish</th><th class="num">Erta ketish</th><th class="num">Zonada</th>'
        f"{extra}<th>Baho</th><th>Ogohlantirishlar</th></tr>"
    )


def render_day(
    day: date,
    reports: Sequence[LessonReport],
    room_names: Mapping[str, str],
    scorer: Scorer,
    notice: str = "",
    features: Features = None,
) -> str:
    scores = [scorer(r) for r in reports]
    known = [s.total for s in scores if s is not None]
    avg = sum(known) / len(known) if known else None
    flagged = sum(1 for r in reports if r.alerts)
    late = sum(1 for r in reports if r.late_min)
    picker = (
        '<form class="picker" method="get" action="/dashboard">'
        f'<a href="/dashboard?date={day - timedelta(days=1):%Y-%m-%d}" aria-label="Oldingi kun">◀</a>'
        f'<input type="date" name="date" value="{day:%Y-%m-%d}" aria-label="Sana">'
        '<button type="submit">Ko\'rish</button>'
        f'<a href="/dashboard?date={day + timedelta(days=1):%Y-%m-%d}" aria-label="Keyingi kun">▶</a></form>'
    )
    tiles = "".join(
        (
            _tile("Darslar", str(len(reports)), "📚"),
            _tile("Kechikkan darslar", str(late), "⏰", warn=late > 0),
            _tile("Ogohlantirishli", str(flagged), "⚠️", warn=flagged > 0),
            _score_tile("O'rtacha baho", avg),
        )
    )
    if reports:
        rows = "".join(
            _lesson_row(r, room_names.get(r.lesson.room_id, r.lesson.room_id), s, features)
            for r, s in zip(reports, scores, strict=True)
        )
        table = f'<div class="wrap"><table><thead>{_lesson_head(features)}</thead><tbody>{rows}</tbody></table></div>'
    else:
        table = '<div class="empty">Bu kun uchun jadvalda dars yo\'q.</div>'
    head = (
        f'<div class="head"><div><h1>Darslar</h1><p>{day:%d.%m.%Y}</p></div>{picker}</div>'
    )
    body = f'{_notice(notice)}{head}<div class="tiles">{tiles}</div>{table}'
    return _page(f"Darslar {day:%d.%m.%Y}", body, active="day")


def _rating_row(place: int, r: TeacherRating, features: Features) -> str:
    width = 0 if r.score is None else max(0, min(100, r.score))
    late = '<span class="muted">—</span>' if r.late_avg is None else f"{r.late_avg:.0f} daq"
    optional = {
        "standing": f'<td class="num">{_pct(r.standing_avg)}</td>',
        "badge": f'<td class="num">{_pct(r.badge_avg)}</td>',
    }
    extra = "".join(cell for key, cell in optional.items() if _shown(features, key))
    return (
        f'<tr><td class="num">{place}</td><td><b>{escape(r.teacher)}</b></td>'
        f"<td>{_score_badge(r.score)}</td>"
        f'<td><div class="bar"><i class="{_kind(r.score) if r.score is not None else ""}" style="width:{width:.0f}%"></i></div></td>'
        f'<td class="num">{r.scored}/{r.lessons}</td><td class="num">{late}</td>'
        f'<td class="num">{_pct(r.presence_avg)}</td>{extra}<td class="num">{r.alerts}</td></tr>'
    )


def _podium(ratings: Sequence[TeacherRating]) -> str:
    top = [r for r in ratings if r.score is not None][:3]
    if not top:
        return ""
    medals = ("🥇", "🥈", "🥉")
    cards = "".join(
        f'<div class="place"><span class="medal">{medal}</span><div><b>{escape(r.teacher)}</b>'
        f'<span class="muted">{r.scored} ta dars baholandi</span></div>{_ring(r.score)}</div>'
        for medal, r in zip(medals, top, strict=False)
    )
    return f'<div class="podium">{cards}</div>'


def render_rating(
    first: date,
    last: date,
    days: int,
    ratings: Sequence[TeacherRating],
    notice: str = "",
    features: Features = None,
) -> str:
    options = "".join(
        f'<option value="{d}"{" selected" if d == days else ""}>{d} kun</option>' for d in (7, 30, 90)
    )
    picker = (
        '<form class="picker" method="get" action="/dashboard/rating">'
        f'<select name="days" aria-label="Davr">{options}</select>'
        f'<input type="date" name="date" value="{last:%Y-%m-%d}" aria-label="Oxirgi kun">'
        '<button type="submit">Ko\'rish</button></form>'
    )
    if ratings:
        optional = {"standing": "Tik turib", "badge": "Bedjik"}
        extra = "".join(f'<th class="num">{label}</th>' for key, label in optional.items() if _shown(features, key))
        rows = "".join(_rating_row(i, r, features) for i, r in enumerate(ratings, start=1))
        table = (
            '<div class="wrap"><table><thead><tr><th class="num">#</th><th>O\'qituvchi</th>'
            '<th>Baho</th><th></th><th class="num">Darslar</th><th class="num">Kechikish</th>'
            f'<th class="num">Zonada</th>{extra}'
            f'<th class="num">Ogohl.</th></tr></thead><tbody>{rows}</tbody></table></div>'
        )
    else:
        table = '<div class="empty">Bu davrda dars yo\'q.</div>'
    head = (
        "<div class=\"head\"><div><h1>O'qituvchilar reytingi</h1>"
        f"<p>{first:%d.%m}–{last:%d.%m.%Y}</p></div>{picker}</div>"
    )
    body = (
        f"{_notice(notice)}{head}{_podium(ratings)}{table}"
        '<p class="note">Baho 0–100: vaqtida kelish/ketish, zonada bo\'lish, tik turish, bedjik, '
        "material — o'lchanmagan yoki o'chirilgan mezon hisobga olinmaydi.</p>"
    )
    return _page("Reyting", body, active="rating")
