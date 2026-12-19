"""Dashboard sahifalari (server tomonda HTML). Barcha matn `html.escape` orqali chiqadi."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from html import escape

from .analyzer import LessonReport
from .scoring import CRITERIA_LABELS, LessonScore, TeacherRating

STYLE = """
:root{--bg:#f6f7f9;--card:#fff;--fg:#1d2330;--muted:#6b7280;--line:#e5e7eb;
--good:#15803d;--mid:#b45309;--bad:#b91c1c;--accent:#2563eb}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--card:#181b21;--fg:#e6e8ec;
--muted:#9aa1ad;--line:#2a2e36;--good:#4ade80;--mid:#fbbf24;--bad:#f87171;--accent:#60a5fa}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
header{display:flex;gap:16px;align-items:center;flex-wrap:wrap;padding:14px 20px;
border-bottom:1px solid var(--line);background:var(--card)}
header b{font-size:16px}nav a{color:var(--muted);text-decoration:none;margin-right:14px}
nav a.on{color:var(--fg);font-weight:600}main{padding:20px;max-width:1300px;margin:auto}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:18px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.tile>span{color:var(--muted);font-size:12px}.tile>div{font-size:22px;font-weight:600}
.tile .score{font-size:18px}form.inline a{color:var(--accent);text-decoration:none;font-size:18px}
.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%}th,td{padding:9px 12px;text-align:left;
border-bottom:1px solid var(--line);vertical-align:top;white-space:nowrap}
th{font-size:12px;color:var(--muted);font-weight:600}td.alerts{white-space:normal;min-width:240px}
tr:last-child td{border-bottom:0}.num{text-align:right;font-variant-numeric:tabular-nums}
.score{display:inline-block;min-width:42px;text-align:center;padding:2px 8px;border-radius:999px;
font-weight:600;color:#fff}.s-good{background:var(--good)}.s-mid{background:var(--mid)}
.s-bad{background:var(--bad)}.s-none{background:var(--line);color:var(--muted)}
.muted{color:var(--muted)}.alert{color:var(--bad)}form.inline{display:flex;gap:8px;align-items:center}
input,button,select{font:inherit;padding:6px 10px;border:1px solid var(--line);border-radius:8px;
background:var(--card);color:var(--fg)}button{background:var(--accent);color:#fff;border:0;cursor:pointer}
.bar{height:6px;background:var(--line);border-radius:3px;min-width:80px}
.bar i{display:block;height:100%;border-radius:3px;background:var(--accent)}
.login{max-width:360px;margin:12vh auto;background:var(--card);border:1px solid var(--line);
border-radius:12px;padding:24px}.login input{width:100%;margin:10px 0}.err{color:var(--bad)}
"""

Scorer = Callable[[LessonReport], LessonScore | None]


def _page(title: str, body: str, active: str = "") -> str:
    nav = "".join(
        f'<a href="{href}" class="{"on" if key == active else ""}">{label}</a>'
        for key, href, label in (
            ("day", "/dashboard", "Kunlik"),
            ("rating", "/dashboard/rating", "Reyting"),
        )
    )
    head = f"<header><b>Kamerachi</b><nav>{nav}</nav></header>" if active else ""
    return (
        '<!doctype html><html lang="uz"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title><style>{STYLE}</style></head>"
        f"<body>{head}<main>{body}</main></body></html>"
    )


def _score_badge(value: float | None) -> str:
    if value is None:
        return '<span class="score s-none">—</span>'
    kind = "good" if value >= 80 else "mid" if value >= 60 else "bad"
    return f'<span class="score s-{kind}">{value:.0f}</span>'


def _pct(value: float | None) -> str:
    return '<span class="muted">—</span>' if value is None else f"{value:.0f}%"


def _counted(value: float | None, counted: bool) -> str:
    """Namuna kam bo'lsa — foiz xira ko'rsatiladi va bahoga kirmaydi."""
    if value is None or counted:
        return _pct(value)
    return f'<span class="muted" title="Namuna kam — bahoga kirmadi">{value:.0f}%*</span>'


def _min(value: int | None) -> str:
    return '<span class="muted">—</span>' if value is None else f"{value} daq"


def _tile(label: str, value: str) -> str:
    return f'<div class="tile"><span>{escape(label)}</span><div>{value}</div></div>'


def render_login(error: bool = False) -> str:
    message = '<p class="err">Token noto\'g\'ri</p>' if error else ""
    body = (
        '<form class="login" method="post" action="/login">'
        "<h2>Kamerachi</h2><p class='muted'>Dashboard tokenini kiriting</p>"
        f'{message}<input type="password" name="token" autocomplete="current-password" '
        'required autofocus><button type="submit">Kirish</button></form>'
    )
    return _page("Kirish", body)


def _lesson_row(report: LessonReport, room_name: str, score: LessonScore | None) -> str:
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
    alerts = "<br>".join(f'<span class="alert">{escape(a)}</span>' for a in report.alerts) or "✓"
    group = f' <span class="muted">({escape(lesson.group)})</span>' if lesson.group else ""
    return (
        f"<tr><td>{lesson.start:%H:%M}–{lesson.end:%H:%M}</td><td>{escape(room_name)}</td>"
        f"<td>{escape(lesson.teacher)}{group}</td>"
        f'<td class="num">{_min(report.late_min)}</td><td class="num">{_min(report.early_leave_min)}</td>'
        f'<td class="num">{_pct(report.presence_pct)}</td><td class="num">{_counted(report.standing_pct, "standing" in measured)}</td>'
        f'<td class="num">{_counted(report.badge_pct, "badge" in measured)}</td>'
        f'<td class="num">{material}</td>'
        f'<td title="{escape(parts)}">{_score_badge(score.total if score else None)}</td>'
        f'<td class="alerts">{alerts}</td></tr>'
    )


def render_day(
    day: date,
    reports: Sequence[LessonReport],
    room_names: Mapping[str, str],
    scorer: Scorer,
    notice: str = "",
) -> str:
    scores = [scorer(r) for r in reports]
    known = [s.total for s in scores if s is not None]
    avg = sum(known) / len(known) if known else None
    flagged = sum(1 for r in reports if r.alerts)
    picker = (
        '<form class="inline" method="get" action="/dashboard">'
        f'<a href="/dashboard?date={day - timedelta(days=1):%Y-%m-%d}">◀</a>'
        f'<input type="date" name="date" value="{day:%Y-%m-%d}">'
        '<button type="submit">Ko\'rish</button>'
        f'<a href="/dashboard?date={day + timedelta(days=1):%Y-%m-%d}">▶</a></form>'
    )
    tiles = "".join(
        (
            _tile("Kun", f"{day:%d.%m.%Y}"),
            _tile("Darslar", str(len(reports))),
            _tile("Ogohlantirishli", str(flagged)),
            _tile("O'rtacha baho", _score_badge(avg)),
        )
    )
    if reports:
        rows = "".join(
            _lesson_row(r, room_names.get(r.lesson.room_id, r.lesson.room_id), s)
            for r, s in zip(reports, scores, strict=True)
        )
        table = (
            '<div class="wrap"><table><thead><tr><th>Vaqt</th><th>Xona</th><th>O\'qituvchi</th>'
            '<th class="num">Kechikish</th><th class="num">Erta ketish</th><th class="num">Zonada</th>'
            '<th class="num">Tik turib</th><th class="num">Bedjik</th><th class="num">Material</th>'
            f"<th>Baho</th><th>Ogohlantirishlar</th></tr></thead><tbody>{rows}</tbody></table></div>"
        )
    else:
        table = '<p class="muted">Bu kun uchun jadvalda dars yo\'q.</p>'
    note = f'<p class="err">{escape(notice)}</p>' if notice else ""
    body = f'{note}<div class="tiles">{tiles}</div><p>{picker}</p>{table}'
    return _page(f"Darslar {day:%d.%m.%Y}", body, active="day")


def _rating_row(place: int, r: TeacherRating) -> str:
    width = 0 if r.score is None else max(0, min(100, r.score))
    late = '<span class="muted">—</span>' if r.late_avg is None else f"{r.late_avg:.0f} daq"
    return (
        f'<tr><td class="num">{place}</td><td>{escape(r.teacher)}</td>'
        f"<td>{_score_badge(r.score)}</td>"
        f'<td><div class="bar"><i style="width:{width:.0f}%"></i></div></td>'
        f'<td class="num">{r.scored}/{r.lessons}</td><td class="num">{late}</td>'
        f'<td class="num">{_pct(r.presence_avg)}</td><td class="num">{_pct(r.standing_avg)}</td>'
        f'<td class="num">{_pct(r.badge_avg)}</td><td class="num">{r.alerts}</td></tr>'
    )


def render_rating(
    first: date, last: date, days: int, ratings: Sequence[TeacherRating], notice: str = ""
) -> str:
    options = "".join(
        f'<option value="{d}"{" selected" if d == days else ""}>{d} kun</option>' for d in (7, 30, 90)
    )
    picker = (
        '<form class="inline" method="get" action="/dashboard/rating">'
        f'<select name="days">{options}</select>'
        f'<input type="date" name="date" value="{last:%Y-%m-%d}">'
        '<button type="submit">Ko\'rish</button></form>'
    )
    if ratings:
        rows = "".join(_rating_row(i, r) for i, r in enumerate(ratings, start=1))
        table = (
            '<div class="wrap"><table><thead><tr><th class="num">#</th><th>O\'qituvchi</th>'
            '<th>Baho</th><th></th><th class="num">Darslar</th><th class="num">Kechikish</th>'
            '<th class="num">Zonada</th><th class="num">Tik turib</th><th class="num">Bedjik</th>'
            f'<th class="num">Ogohl.</th></tr></thead><tbody>{rows}</tbody></table></div>'
        )
    else:
        table = '<p class="muted">Bu davrda dars yo\'q.</p>'
    note = f'<p class="err">{escape(notice)}</p>' if notice else ""
    body = (
        f"{note}<h2>O'qituvchilar reytingi · {first:%d.%m}–{last:%d.%m.%Y}</h2>"
        f"<p>{picker}</p>{table}"
        '<p class="muted">Baho: vaqtida kelish/ketish, zonada bo\'lish, tik turish, bedjik, '
        "material — o'lchanmagan mezon hisobga olinmaydi.</p>"
    )
    return _page("Reyting", body, active="rating")
