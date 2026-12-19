#!/usr/bin/env python3
"""Build index.html from data.json. Static output: no scripts, no external requests."""
import json
import sys
from collections import OrderedDict
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TREND_ORDER = {"Downgrade": 0, "Negative": 1, "Verify": 2, "Stable": 3, "Positive": 4, "Upgrade": 5}
TREND_CLASS = {"Downgrade": "bad", "Negative": "warn", "Verify": "muted", "Positive": "good", "Upgrade": "good"}


def e(v):
    return escape("" if v is None else str(v))


def fmt_date(s):
    if not s:
        return "—"
    try:
        d = date.fromisoformat(str(s)[:10])
    except ValueError:
        return e(s)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def link(url, label):
    if url and str(url).startswith(("https://", "http://")):
        return f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(label or "Source")}</a>'
    return e(label)


def pill(text, cls):
    return f'<span class="pill {cls}">{e(text)}</span>' if text else ""


def action_class(a):
    if a == "Downgrade":
        return "bad"
    if a in ("Outlook change", "Watch", "Watch maintained"):
        return "warn"
    if a == "Upgrade":
        return "good"
    return "muted"


def chart(actions):
    months = OrderedDict()
    for a in sorted(actions, key=lambda r: r.get("date") or ""):
        if not a.get("date"):
            continue
        k = a["date"][:7]
        r = months.setdefault(k, {"down": 0, "other": 0})
        r["down" if a.get("action") == "Downgrade" else "other"] += 1
    if not months:
        return "<p class='note'>No dated actions yet.</p>"
    W, H, ml, mr, mt, mb = 1100, 260, 32, 8, 14, 28
    n = len(months)
    ymax = max(r["down"] + r["other"] for r in months.values()) or 1
    step = (W - ml - mr) / n
    bw = step * 0.62
    y = lambda v: H - mb - (H - mt - mb) * v / ymax
    parts = []
    for t in range(0, ymax + 1, max(1, ymax // 5 or 1)):
        parts.append(f'<line x1="{ml}" x2="{W-mr}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="grid"/>')
        parts.append(f'<text x="{ml-6}" y="{y(t)+4:.1f}" text-anchor="end">{t}</text>')
    for i, (k, r) in enumerate(months.items()):
        x = ml + i * step + (step - bw) / 2
        lab = datetime.strptime(k, "%Y-%m").strftime("%b '%y")
        tip = f"{datetime.strptime(k, '%Y-%m').strftime('%B %Y')}: {r['down']} downgrades, {r['other']} other actions"
        parts.append(f'<g><title>{e(tip)}</title>')
        parts.append(f'<rect x="{x:.1f}" y="{y(r["down"]):.1f}" width="{bw:.1f}" height="{y(0)-y(r["down"]):.1f}" class="down"/>')
        parts.append(f'<rect x="{x:.1f}" y="{y(r["down"]+r["other"]):.1f}" width="{bw:.1f}" height="{y(r["down"])-y(r["down"]+r["other"]):.1f}" class="other"/>')
        total = r["down"] + r["other"]
        parts.append(f'<text x="{x+bw/2:.1f}" y="{y(total)-4:.1f}" text-anchor="middle" class="val">{total}</text></g>')
        parts.append(f'<text x="{x+bw/2:.1f}" y="{H-mb+16}" text-anchor="middle">{e(lab)}</text>')
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Rating actions per month, split into downgrades and other actions" '
            f'preserveAspectRatio="xMinYMin meet">{"".join(parts)}</svg>')


def build(data):
    wl = sorted(data["watchlist"], key=lambda r: (TREND_ORDER.get(r.get("trend"), 9), "" if r.get("last_action") else "1", "".join(chr(0x10FFFF - ord(c)) for c in (r.get("last_action") or ""))))
    actions = sorted(data["actions"], key=lambda r: r.get("date") or "", reverse=True)
    cats = sorted(data["catalysts"], key=lambda r: r.get("date") or "", reverse=True)

    as_of = datetime.fromisoformat(data["as_of"])
    cutoff = (as_of.date() - timedelta(days=90)).isoformat()
    down90 = sum(1 for a in actions if a.get("action") == "Downgrade" and (a.get("date") or "") >= cutoff)
    neg = sum(1 for r in wl if r.get("trend") in ("Downgrade", "Negative"))
    latest = actions[0]["date"] if actions else None

    def sub(v):
        return f"<div class='sub'>{e(v)}</div>" if v else ""

    wl_rows = "".join(
        f"<tr><td><div class='strong'>{e(r['insurer'])}</div>{sub(r.get('group'))}</td>"
        f"<td>{pill(r.get('trend'), TREND_CLASS.get(r.get('trend'), ''))}</td>"
        f"<td><div class='rt'>{e(r.get('ambest') or '—')}</div>{sub(r.get('ambest_outlook'))}</td>"
        f"<td class='rt'>{e(r.get('sp') or '—')}</td><td class='rt'>{e(r.get('fitch') or '—')}</td>"
        f"<td class='nw'>{fmt_date(r.get('last_action'))}</td>"
        f"<td>{e(r.get('driver') or '')}<div class='sub'>{link(r.get('source_url'), r.get('source_label'))}</div></td></tr>"
        for r in wl)
    def change(a):
        f, t = a.get("from"), a.get("to")
        main = f"{e(f)} → {e(t)}" if (f or t) and f != t else e(t or f or "—")
        return f"<div class='rt'>{main}</div>{sub(a.get('outlook'))}"

    act_rows = "".join(
        f"<tr><td class='nw'>{fmt_date(a.get('date'))}</td><td class='strong'>{e(a['insurer'])}</td><td>{e(a.get('agency'))}</td>"
        f"<td>{pill(a.get('action'), action_class(a.get('action')))}</td><td>{change(a)}</td>"
        f"<td>{e(a.get('driver') or '')}<div class='sub'>{link(a.get('source_url'), a.get('source_label'))}</div></td></tr>"
        for a in actions)
    cat_rows = "".join(
        f"<tr><td class='nw'>{fmt_date(c.get('date'))}</td><td>{pill(c.get('type'), 'muted')}</td>"
        f"<td>{e(c.get('item'))}</td>"
        f"<td>{e(c.get('watch') or '')}<div class='sub'>{link(c.get('source_url'), c.get('source_label'))}</div></td></tr>"
        for c in cats)

    as_of_txt = f"{as_of.strftime('%b')} {as_of.day}, {as_of.year} at {as_of.strftime('%I:%M %p').lstrip('0')} ET"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Insurer ratings watch</title>
<style>
:root{{--fg:#1f1e1c;--muted:#6b6a66;--line:#e4e2dc;--panel:#fbfaf7;--bad:#b42318;--warn:#b54708;--good:#067647;--down:#c2410c;--other:#c9c5bb}}
*{{box-sizing:border-box}}
body{{margin:0;font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--fg);background:#fff}}
main{{max-width:1400px;margin:0 auto;padding:28px 20px 48px;display:flex;flex-direction:column;gap:24px}}
h1{{font:400 30px/1.2 Georgia,"Times New Roman",serif;margin:0}}
h2{{font-size:17px;font-weight:600;margin:0 0 4px}}
.lede{{margin:8px 0 0;color:var(--muted);font-size:15px}}
.lede b{{color:var(--fg);font-variant-numeric:tabular-nums}}
.asof{{color:var(--muted);font-size:12px;margin-top:6px}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}}
.tile{{border:1px solid var(--line);border-radius:10px;padding:14px 16px;background:var(--panel)}}
.tile .n{{font:400 30px/1.1 Georgia,serif;font-variant-numeric:tabular-nums}}
.tile .l{{color:var(--muted);font-size:12px;margin-top:4px}}
section.card{{border:1px solid var(--line);border-radius:10px;padding:18px;background:var(--panel)}}
.note{{color:var(--muted);font-size:12px;margin:0 0 10px}}
.tw{{overflow-x:auto}}
@media (max-width:760px){{table{{table-layout:auto;min-width:720px}}}}
table{{border-collapse:collapse;width:100%;table-layout:fixed;font-size:13px;font-variant-numeric:tabular-nums}}
th{{text-align:left;font-weight:600;color:var(--muted);border-bottom:1px solid var(--line);padding:7px 8px;background:#f3f1ec;position:sticky;top:0;z-index:1}}
td{{padding:8px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}}
.sub{{color:var(--muted);font-size:12px;margin-top:2px}} .rt{{font-weight:600}}
tr:hover td{{background:#f6f4ef}}
td.nw{{white-space:nowrap}} td.wide{{min-width:240px}} .strong{{font-weight:600}}
a{{color:#1d4ed8;text-decoration:none}} a:hover{{text-decoration:underline}}
.pill{{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;border:1px solid var(--line);white-space:nowrap}}
.pill.bad{{color:var(--bad);border-color:var(--bad)}} .pill.warn{{color:var(--warn);border-color:var(--warn)}}
.pill.good{{color:var(--good);border-color:var(--good)}} .pill.muted{{color:var(--muted)}}
.legend{{display:flex;gap:16px;font-size:12px;color:var(--muted);margin:6px 0 8px}}
.sw{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:middle}}
svg{{width:100%;height:auto}} svg text{{font-size:11px;fill:var(--muted)}} svg text.val{{fill:var(--fg)}}
svg .grid{{stroke:var(--line)}} svg .down{{fill:var(--down)}} svg .other{{fill:var(--other)}}
footer{{color:var(--muted);font-size:12px}}
</style>
</head>
<body>
<main>
<header>
<h1>Insurer ratings watch</h1>
<p class="lede"><b>{down90}</b> downgrades logged in the last 90 days. <b>{neg}</b> watchlist names are on a downgrade or negative trend. Latest action: <b>{fmt_date(latest)}</b>.</p>
<div class="asof">Updated {e(as_of_txt)}. Public rating-agency actions, filings and news only.</div>
</header>

<div class="tiles">
<div class="tile"><div class="n">{down90}</div><div class="l">Downgrades, last 90 days</div></div>
<div class="tile"><div class="n">{neg}</div><div class="l">Names on downgrade / negative trend</div></div>
<div class="tile"><div class="n">{len(wl)}</div><div class="l">Insurers on watchlist</div></div>
<div class="tile"><div class="n">{e(fmt_date(latest))}</div><div class="l">Latest rating action</div></div>
</div>

<section class="card" id="watchlist">
<h2>Watchlist</h2>
<p class="note">Downgrades and negative trends first, then most recent action. "Verify" means the current rating has not been confirmed with the agency.</p>
<div class="tw"><table>
<colgroup><col style="width:22%"><col style="width:10%"><col style="width:15%"><col style="width:10%"><col style="width:12%"><col style="width:10%"><col></colgroup>
<thead><tr><th>Insurer / group</th><th>Trend</th><th>AM Best / outlook</th><th>S&amp;P</th><th>Fitch</th><th>Last action</th><th>Driver / source</th></tr></thead>
<tbody>{wl_rows}</tbody></table></div>
</section>

<section class="card" id="by-month">
<h2>Rating actions by month</h2>
<div class="legend"><span><span class="sw" style="background:var(--down)"></span>Downgrades</span><span><span class="sw" style="background:var(--other)"></span>Outlook, watch and other actions</span></div>
{chart(actions)}
</section>

<section class="card" id="actions">
<h2>Rating actions</h2>
<div class="tw"><table>
<colgroup><col style="width:10%"><col style="width:20%"><col style="width:9%"><col style="width:13%"><col style="width:18%"><col></colgroup>
<thead><tr><th>Date</th><th>Insurer</th><th>Agency</th><th>Action</th><th>Rating change / outlook</th><th>Driver / source</th></tr></thead>
<tbody>{act_rows}</tbody></table></div>
</section>

<section class="card" id="catalysts">
<h2>Catalysts</h2>
<p class="note">Investigations, regulatory changes and sector events.</p>
<div class="tw"><table>
<colgroup><col style="width:10%"><col style="width:11%"><col style="width:42%"><col></colgroup>
<thead><tr><th>Date</th><th>Type</th><th>Item</th><th>What to watch / source</th></tr></thead>
<tbody>{cat_rows}</tbody></table></div>
</section>

<footer>Compiled from public rating-agency announcements, statutory filings and news reports, each linked at its row. Not investment advice. Ratings can change after the time shown above.</footer>
</main>
</body>
</html>
"""


if __name__ == "__main__":
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    (ROOT / "index.html").write_text(build(data), encoding="utf-8")
    print(f"Built index.html: {len(data['watchlist'])} insurers, {len(data['actions'])} actions, {len(data['catalysts'])} catalysts")
    sys.exit(0)
