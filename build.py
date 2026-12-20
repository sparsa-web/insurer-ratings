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
TREND_CLASS = {"Downgrade": "neg", "Negative": "warn", "Verify": "muted", "Stable": "plain", "Positive": "pos", "Upgrade": "pos"}
PE_TYPES = ("PE / alt manager", "Private investor")
OWN_ORDER = ["PE / alt manager", "Private investor", "Private, diversified", "Public"]
NEGATIVE = ("Downgrade", "Negative")


def e(v):
    return escape("" if v is None else str(v))


def fmt_date(s, short=False):
    if not s:
        return "—"
    try:
        d = date.fromisoformat(str(s)[:10])
    except ValueError:
        return e(s)
    return f"{d.strftime('%b')} {d.day}" + ("" if short else f", {d.year}")


def link(url, label):
    if url and str(url).startswith(("https://", "http://")):
        return f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(label or "Source")}</a>'
    return e(label)


def tag(text, cls):
    return f'<span class="tag {cls}">{e(text)}</span>' if text else "—"


def sub(v):
    return f"<div class='sub'>{e(v)}</div>" if v else ""


def rating_line(r):
    parts = []
    if r.get("ambest"):
        o = r.get("ambest_outlook")
        parts.append(f"AM Best {r['ambest']}" + (f" ({o})" if o and o not in ("Stable",) else ""))
    if r.get("sp"):
        parts.append(f"S&P {r['sp']}")
    if r.get("fitch"):
        parts.append(f"Fitch {r['fitch']}")
    return " · ".join(parts) or "—"


def action_class(a):
    if a == "Downgrade":
        return "neg"
    if a in ("Outlook change", "Watch", "Watch maintained"):
        return "warn"
    if a == "Upgrade":
        return "pos"
    return "plain"


def chart(actions, W=760, H=250, cls='', lab_fmt='%b %y'):
    months = OrderedDict()
    for a in sorted(actions, key=lambda r: r.get("date") or ""):
        if not a.get("date"):
            continue
        r = months.setdefault(a["date"][:7], {"down": 0, "other": 0})
        r["down" if a.get("action") == "Downgrade" else "other"] += 1
    if not months:
        return "<p class='note'>No dated actions yet.</p>"
    ml, mr, mt, mb = 28, 6, 18, 26
    n = len(months)
    ymax = max(r["down"] + r["other"] for r in months.values()) or 1
    step = (W - ml - mr) / n
    bw = min(step * 0.6, 56)
    y = lambda v: H - mb - (H - mt - mb) * v / ymax
    parts = []
    for t in range(0, ymax + 1, max(1, (ymax + 4) // 5)):
        parts.append(f'<line x1="{ml}" x2="{W-mr}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="grid"/>')
        parts.append(f'<text x="{ml-8}" y="{y(t)+4:.1f}" text-anchor="end">{t}</text>')
    for i, (k, r) in enumerate(months.items()):
        x = ml + i * step + (step - bw) / 2
        m = datetime.strptime(k, "%Y-%m")
        total = r["down"] + r["other"]
        parts.append(f'<g><title>{e(m.strftime("%B %Y"))}: {r["down"]} downgrades, {r["other"]} other actions</title>')
        parts.append(f'<rect x="{x:.1f}" y="{y(r["down"]):.1f}" width="{bw:.1f}" height="{y(0)-y(r["down"]):.1f}" class="down"/>')
        parts.append(f'<rect x="{x:.1f}" y="{y(total):.1f}" width="{bw:.1f}" height="{y(r["down"])-y(total):.1f}" class="other"/>')
        parts.append(f'<text x="{x+bw/2:.1f}" y="{y(total)-5:.1f}" text-anchor="middle" class="val">{total}</text></g>')
        parts.append(f'<text x="{x+bw/2:.1f}" y="{H-mb+16}" text-anchor="middle">{e(m.strftime(lab_fmt))}</text>')
    parts.append(f'<line x1="{ml}" x2="{W-mr}" y1="{y(0):.1f}" y2="{y(0):.1f}" class="axis"/>')
    return (f'<svg class="{cls}" viewBox="0 0 {W} {H}" role="img" aria-label="Rating actions per month, split into downgrades and other actions">'
            f'{"".join(parts)}</svg>')


def build(data, extras=None):
    extras = extras or {}
    wl = sorted(data["watchlist"], key=lambda r: (TREND_ORDER.get(r.get("trend"), 9), r.get("last_action") is None,
                                                  "".join(chr(0x10FFFF - ord(c)) for c in (r.get("last_action") or ""))))
    actions = sorted(data["actions"], key=lambda r: r.get("date") or "", reverse=True)
    cats = sorted(data["catalysts"], key=lambda r: r.get("date") or "", reverse=True)

    as_of = datetime.fromisoformat(data["as_of"])
    cutoff = (as_of.date() - timedelta(days=90)).isoformat()
    down90 = sum(1 for a in actions if a.get("action") == "Downgrade" and (a.get("date") or "") >= cutoff)
    neg = [r for r in wl if r.get("trend") in NEGATIVE]
    pe = [r for r in wl if r.get("ownership") in PE_TYPES]
    pe_neg = [r for r in pe if r.get("trend") in NEGATIVE]
    latest = actions[0]["date"] if actions else None

    # Summary by ownership
    own_rows = ""
    for o in OWN_ORDER + sorted({r.get("ownership") or "Not classified" for r in wl} - set(OWN_ORDER)):
        grp = [r for r in wl if (r.get("ownership") or "Not classified") == o]
        if not grp:
            continue
        dn = sum(1 for r in grp if r.get("trend") == "Downgrade")
        ng = sum(1 for r in grp if r.get("trend") == "Negative")
        ot = len(grp) - dn - ng
        flag = " <span class='pe'>PE</span>" if o in PE_TYPES else ""
        own_rows += (f"<tr><td class='nw'>{e(o)}{flag}</td><td class='num'>{len(grp)}</td><td class='num negt'>{dn or '–'}</td>"
                     f"<td class='num warnt'>{ng or '–'}</td><td class='num'>{ot or '–'}</td></tr>")
    own_rows += (f"<tr class='tot'><td>Total</td><td class='num'>{len(wl)}</td>"
                 f"<td class='num'>{sum(1 for r in wl if r.get('trend') == 'Downgrade')}</td>"
                 f"<td class='num'>{sum(1 for r in wl if r.get('trend') == 'Negative')}</td>"
                 f"<td class='num'>{len(wl) - len(neg)}</td></tr>")

    wl_rows = "".join(
        f"<tr><td><div class='name'>{e(r['insurer'])}"
        f"{' <span class=pe>PE</span>' if r.get('ownership') in PE_TYPES else ''}</div>{sub(r.get('group'))}</td>"
        f"<td class='own'>{e(r.get('ownership') or '—')}</td>"
        f"<td>{tag(r.get('trend'), TREND_CLASS.get(r.get('trend'), 'plain'))}</td>"
        f"<td><div class='rt'>{e(r.get('ambest') or '—')}</div>{sub(r.get('ambest_outlook'))}</td>"
        f"<td class='rt'>{e(r.get('sp') or '—')}</td><td class='rt'>{e(r.get('fitch') or '—')}</td>"
        f"<td class='nw'>{fmt_date(r.get('last_action'))}</td>"
        f"<td>{e(r.get('driver') or '')}<div class='src'>{link(r.get('source_url'), r.get('source_label'))}</div></td></tr>"
        for r in wl)

    def change(a):
        f, t = a.get("from"), a.get("to")
        main = f"{e(f)} → {e(t)}" if (f or t) and f != t else e(t or f or "—")
        return f"<div class='rt'>{main}</div>{sub(a.get('outlook'))}"

    act_rows = "".join(
        f"<tr><td class='nw'>{fmt_date(a.get('date'))}</td><td class='name'>{e(a['insurer'])}</td><td>{e(a.get('agency'))}</td>"
        f"<td>{tag(a.get('action'), action_class(a.get('action')))}</td><td>{change(a)}</td>"
        f"<td>{e(a.get('driver') or '')}<div class='src'>{link(a.get('source_url'), a.get('source_label'))}</div></td></tr>"
        for a in actions)
    cat_rows = "".join(
        f"<tr><td class='nw'>{fmt_date(c.get('date'))}</td><td>{tag(c.get('type'), 'plain')}</td><td>{e(c.get('item'))}</td>"
        f"<td>{e(c.get('watch') or '')}<div class='src'>{link(c.get('source_url'), c.get('source_label'))}</div></td></tr>"
        for c in cats)

    by_name = {r["insurer"]: r for r in wl}
    recent_cut = (as_of.date() - timedelta(days=183)).isoformat()
    pc = {x["insurer"]: x for x in extras.get("private_credit", [])}
    rows_k = []
    for r in wl:
        neg_recent = r.get("trend") in NEGATIVE and (r.get("last_action") or "") >= recent_cut
        if neg_recent or r["insurer"] in pc:
            rows_k.append((neg_recent, r))
    rows_k.sort(key=lambda t: (t[0], t[1].get("last_action") or "", t[1].get("trend") == "Downgrade"), reverse=True)
    pri_rows = ""
    for neg_recent, r in rows_k:
        pe_tag = " <span class=pe>PE</span>" if r.get("ownership") in PE_TYPES else ""
        why = ""
        if neg_recent:
            why += tag(r.get("trend"), TREND_CLASS.get(r.get("trend"), "plain")) + " "
        if r["insurer"] in pc:
            why += "<span class='tag pc'>High private credit</span>"
        det = ""
        if neg_recent and r.get("driver"):
            det += f"<div>{e(r.get('driver'))} <span class='src'>{link(r.get('source_url'), r.get('source_label'))}</span></div>"
        if r["insurer"] in pc:
            x = pc[r["insurer"]]
            det += f"<div class='pcl'>{e(x['metric'])} <span class='src'>{link(x.get('source_url'), x.get('source_label'))}</span></div>"
        ratings = rating_line(r)
        pri_rows += (f"<tr><td><div class='name'>{e(r['insurer'])}{pe_tag}</div>{sub(r.get('group'))}{sub(r.get('ownership'))}</td>"
                     f"<td class='why'>{why}</td><td class='nw'>{fmt_date(r.get('last_action')) if neg_recent else '—'}</td>"
                     f"<td class='rt'>{e(ratings)}</td><td>{det}</td></tr>")
    key_names = {r["insurer"] for _, r in rows_k}
    mon_rows = ""
    for r in wl:
        if r["insurer"] in key_names:
            continue
        pe_tag = " <span class=pe>PE</span>" if r.get("ownership") in PE_TYPES else ""
        mon_rows += (f"<tr><td><div class='name'>{e(r['insurer'])}{pe_tag}</div>{sub(r.get('group'))}</td>"
                     f"<td class='own'>{e(r.get('ownership') or '—')}</td><td class='rt'>{e(rating_line(r))}</td>"
                     f"<td>{e(r.get('driver') or '')}<div class='src'>{link(r.get('source_url'), r.get('source_label'))}</div></td></tr>")
    for c in extras.get("also_checked", []):
        mon_rows += (f"<tr><td><div class='name'>{e(c['insurer'])}</div></td><td class='own'>{e(c.get('owner'))}</td>"
                     f"<td class='rt'>{e(c.get('ratings') or '—')}</td><td>{e(c.get('result'))}<div class='src'>{link(c.get('source_url'), c.get('source_label'))}</div></td></tr>")
    chk_rows = "".join(
        f"<tr><td class='name'>{e(c['insurer'])}</td><td class='own'>{e(c.get('owner'))}</td>"
        f"<td>{e(c.get('result'))}<div class='src'>{link(c.get('source_url'), c.get('source_label'))}</div></td></tr>"
        for c in extras.get("also_checked", []))
    fil_rows = "".join(
        f"<tr><td class='name'>{e(f['company'])}</td><td>{e(f.get('filing'))}</td><td>{e(f.get('item'))}</td>"
        f"<td class='num rt'>{e(f.get('amount'))}</td><td class='nw'>{link(f.get('source_url'), 'Filing')}</td></tr>"
        for f in extras.get("filings", []))
    ex_date = fmt_date(extras.get("as_of")) if extras.get("as_of") else ""
    summary = f"<p class='summary'><b>Summary view{(' (' + ex_date + ')') if ex_date else ''}:</b> {e(extras['summary'])}</p>" if extras.get("summary") else ""
    pri_sec = (f"""<section id="priority">
<h2>Key names: recent negative actions and high private-credit exposure</h2>
<p class="note">Listed if an agency downgraded, moved to negative outlook or put on watch in the last six months, or if a published figure shows heavy private-credit or affiliated-asset exposure. Most recent action first.</p>
<div class="tw"><table class="wide">
<colgroup><col style="width:22%"><col style="width:15%"><col style="width:10%"><col style="width:16%"><col></colgroup>
<thead><tr><th>Insurer / owner</th><th>Why listed</th><th>Last action</th><th>Ratings</th><th>Detail / source</th></tr></thead>
<tbody>{pri_rows}</tbody></table></div>
</section>""" if pri_rows else "")
    chk_sec = (f"""<section id="also-checked">
<h2>Also monitored: no recent negative action</h2>
<p class="note">Everything else on the watchlist, plus large annuity writers checked with no negative action found.</p>
<div class="tw"><table class="wide">
<colgroup><col style="width:22%"><col style="width:14%"><col style="width:20%"><col></colgroup>
<thead><tr><th>Insurer / owner</th><th>Ownership</th><th>Ratings</th><th>Status / source</th></tr></thead>
<tbody>{mon_rows}</tbody></table></div>
</section>""" if mon_rows else "")
    fil_sec = (f"""<section id="filings">
<h2>From statutory filings</h2>
<p class="note">Figures as reported in the company's own statutory filings. Fund-level detail is not disclosed.</p>
<div class="tw"><table class="wide">
<colgroup><col style="width:17%"><col style="width:22%"><col><col style="width:13%"><col style="width:7%"></colgroup>
<thead><tr><th>Company</th><th>Filing</th><th>Item</th><th class="num">Amount</th><th>Source</th></tr></thead>
<tbody>{fil_rows}</tbody></table></div>
</section>""" if fil_rows else "")

    as_of_txt = f"{as_of.strftime('%b')} {as_of.day}, {as_of.year}, {as_of.strftime('%I:%M %p').lstrip('0')} ET"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Insurer Ratings Watch</title>
<style>
:root{{--navy:#0b2545;--navy2:#13315c;--ink:#1a1a1a;--muted:#5f6670;--rule:#d5d9de;--light:#f4f6f8;--neg:#a4161a;--warn:#b26200;--pos:#1b6e3a}}
*{{box-sizing:border-box}}
body{{margin:0;font:13px/1.45 "Segoe UI",Arial,Helvetica,sans-serif;color:var(--ink);background:#fff}}
.band{{background:var(--navy);color:#fff}}
.band .in{{max-width:1400px;margin:0 auto;padding:18px 24px 16px;display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}}
.band h1{{font:400 26px/1.15 Georgia,"Times New Roman",serif;margin:0;letter-spacing:.2px}}
.band .sub1{{color:#c6d0dc;font-size:12px;margin-top:4px}}
.band .asof{{color:#c6d0dc;font-size:12px;text-align:right}}
.band .asof b{{color:#fff;font-weight:600}}
main{{max-width:1400px;margin:0 auto;padding:18px 24px 40px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));border:1px solid var(--rule);border-top:3px solid var(--navy);margin-bottom:22px}}
.kpi{{padding:12px 16px;border-right:1px solid var(--rule)}}
.kpi:last-child{{border-right:0}}
.kpi .n{{font:600 24px/1.1 "Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums;color:var(--navy)}}
.kpi .n.neg{{color:var(--neg)}}
.kpi .l{{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.5px;margin-top:4px}}
h2{{font-size:12px;font-weight:700;color:var(--navy);text-transform:uppercase;letter-spacing:.8px;margin:26px 0 8px;padding-bottom:6px;border-bottom:2px solid var(--navy)}}
.note{{color:var(--muted);font-size:12px;margin:0 0 8px}}
.grid2{{display:grid;grid-template-columns:minmax(360px,1fr) 1.6fr;gap:28px;align-items:start}}
@media (max-width:900px){{.grid2{{grid-template-columns:1fr}}}}
.tw{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%;table-layout:fixed;font-variant-numeric:tabular-nums}}
th{{text-align:left;font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.4px;color:#fff;background:var(--navy2);padding:7px 8px}}
td{{padding:7px 8px;border-bottom:1px solid var(--rule);vertical-align:top;overflow-wrap:anywhere}}
tbody tr:nth-child(even) td{{background:var(--light)}}
td.num,th.num{{text-align:right}} td.nw{{white-space:nowrap}}
tr.tot td{{font-weight:700;border-top:2px solid var(--navy);background:#fff!important}}
.name{{font-weight:600}} .rt{{font-weight:600}}
.sub{{color:var(--muted);font-size:12px;margin-top:2px}}
.src{{font-size:11.5px;margin-top:3px}}
.own{{color:var(--muted);font-size:12px}}
a{{color:var(--navy2);text-decoration:underline;text-decoration-color:#9fb0c4}} a:hover{{color:var(--neg)}}
.tag{{display:inline-block;padding:1px 6px;font-size:11px;font-weight:600;border:1px solid;border-radius:2px;white-space:nowrap;text-transform:uppercase;letter-spacing:.3px}}
.tag.neg{{color:var(--neg);border-color:var(--neg);background:#fbeeee}}
.tag.warn{{color:var(--warn);border-color:var(--warn);background:#fdf4e7}}
.tag.pos{{color:var(--pos);border-color:var(--pos)}}
.tag.muted{{color:var(--muted);border-color:var(--rule)}}
td.why .tag{{margin:0 4px 4px 0}}
.tag.pc{{color:#4a2c7a;border-color:#4a2c7a;background:#f3eefa}}
.pcl{{margin-top:4px;padding-left:8px;border-left:2px solid #4a2c7a}}
.tag.plain{{color:var(--navy2);border-color:#9fb0c4}}
.pe{{white-space:nowrap;display:inline-block;margin-left:6px;padding:0 4px;font-size:10px;font-weight:700;color:#fff;background:var(--navy);border-radius:2px;vertical-align:1px;letter-spacing:.4px}}
.negt{{color:var(--neg);font-weight:600}} .warnt{{color:var(--warn);font-weight:600}}
.legend{{display:flex;gap:18px;font-size:11.5px;color:var(--muted);margin:0 0 4px}}
.sw{{display:inline-block;width:10px;height:10px;margin-right:6px;vertical-align:-1px}}
svg{{width:100%;height:auto;display:block}} svg text{{font-size:11px;fill:var(--muted)}} svg text.val{{fill:var(--ink);font-weight:600}}
svg .grid{{stroke:#e6e9ed}} svg .axis{{stroke:#8a939e}} svg .down{{fill:var(--neg)}} svg .other{{fill:#9fb0c4}}
td.rank{{font-weight:700;color:var(--navy)}}
.summary{{margin:-8px 0 4px;padding:10px 14px;background:var(--light);border-left:3px solid var(--navy);font-size:13px}}
nav.toc{{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--rule)}}
nav.toc .in{{max-width:1400px;margin:0 auto;padding:0 24px;display:flex;gap:2px;overflow-x:auto;white-space:nowrap;scrollbar-width:none}}
nav.toc a{{display:inline-block;padding:9px 10px;font-size:11.5px;font-weight:600;text-transform:uppercase;letter-spacing:.5px;color:var(--navy2);text-decoration:none;border-bottom:2px solid transparent}}
nav.toc a:hover{{border-bottom-color:var(--navy)}}
section{{scroll-margin-top:44px}}
@media (max-width:760px){{
  .band .in{{padding:14px 16px 12px}} .band h1{{font-size:21px}} .band .asof{{text-align:left}}
  nav.toc .in{{padding:0 10px}}
  main{{padding:14px 14px 32px}}
  .kpis{{grid-template-columns:1fr 1fr}}
  .kpi{{border-bottom:1px solid var(--rule)}} .kpi:nth-child(2n){{border-right:0}}
  .kpi:last-child{{grid-column:1 / -1;border-bottom:0}}
  .kpi .n{{font-size:20px}}
  .summary{{margin-top:0}}
  h2{{margin-top:22px}}
  table.wide,table.wide tbody,table.wide tr,table.wide td{{display:block;width:100%}}
  table.wide colgroup,table.wide thead{{display:none}}
  table.wide tr{{border:1px solid var(--rule);border-left:3px solid var(--navy);margin:0 0 10px;padding:8px 10px;background:#fff}}
  table.wide tbody tr:nth-child(even) td{{background:transparent}}
  table.wide td{{display:grid;grid-template-columns:92px 1fr;gap:8px;border:0;padding:3px 0;background:transparent}}
  table.wide td::before{{color:var(--muted);font-size:10.5px;font-weight:600;text-transform:uppercase;letter-spacing:.4px;padding-top:2px}}
  #priority td:nth-child(1),#watchlist td:nth-child(1),#actions td:nth-child(2),#also-checked td:nth-child(1),#filings td:nth-child(1){{grid-template-columns:1fr}}
  #priority td:nth-child(1)::before,#watchlist td:nth-child(1)::before,#actions td:nth-child(2)::before,#also-checked td:nth-child(1)::before,#filings td:nth-child(1)::before{{display:none}}
  #watchlist td:nth-child(1) .name,#priority td:nth-child(1) .name,#actions td:nth-child(2){{font-size:14px}}
  td.num{{text-align:left}}
  table.wide td > .tag{{justify-self:start}}
  table.wide td > span.tag{{width:auto}}
}}
@media (min-width:761px){{ table.wide td::before{{content:none!important}} svg.chart-m{{display:none}} }}
@media (max-width:760px){{ svg.chart-d{{display:none}} }}
#watchlist td:nth-child(1)::before{{content:"Insurer"}}
#watchlist td:nth-child(2)::before{{content:"Ownership"}}
#watchlist td:nth-child(3)::before{{content:"Trend"}}
#watchlist td:nth-child(4)::before{{content:"AM Best"}}
#watchlist td:nth-child(5)::before{{content:"S&P"}}
#watchlist td:nth-child(6)::before{{content:"Fitch"}}
#watchlist td:nth-child(7)::before{{content:"Last action"}}
#watchlist td:nth-child(8)::before{{content:"Driver"}}
#actions td:nth-child(1)::before{{content:"Date"}}
#actions td:nth-child(2)::before{{content:"Insurer"}}
#actions td:nth-child(3)::before{{content:"Agency"}}
#actions td:nth-child(4)::before{{content:"Action"}}
#actions td:nth-child(5)::before{{content:"Change"}}
#actions td:nth-child(6)::before{{content:"Driver"}}
#catalysts td:nth-child(1)::before{{content:"Date"}}
#catalysts td:nth-child(2)::before{{content:"Type"}}
#catalysts td:nth-child(3)::before{{content:"Item"}}
#catalysts td:nth-child(4)::before{{content:"Watch"}}
#filings td:nth-child(1)::before{{content:"Company"}}
#filings td:nth-child(2)::before{{content:"Filing"}}
#filings td:nth-child(3)::before{{content:"Item"}}
#filings td:nth-child(4)::before{{content:"Amount"}}
#filings td:nth-child(5)::before{{content:"Source"}}
#priority td:nth-child(2)::before{{content:"Why listed"}}
#priority td:nth-child(3)::before{{content:"Last action"}}
#priority td:nth-child(4)::before{{content:"Ratings"}}
#priority td:nth-child(5)::before{{content:"Detail"}}
#also-checked td:nth-child(2)::before{{content:"Ownership"}}
#also-checked td:nth-child(3)::before{{content:"Ratings"}}
#also-checked td:nth-child(4)::before{{content:"Status"}}
footer{{margin-top:28px;padding-top:10px;border-top:1px solid var(--rule);color:var(--muted);font-size:11.5px}}
</style>
</head>
<body>
<div class="band"><div class="in">
<div><h1>Insurer Ratings Watch</h1><div class="sub1">US life, annuity and related insurers &middot; rating actions, with a focus on downgrades</div></div>
<div class="asof">As of <b>{e(as_of_txt)}</b><br>Public rating-agency actions, filings and news</div>
</div></div>
<nav class="toc"><div class="in">
<a href="#priority">Key names</a><a href="#ownership">Ownership</a><a href="#by-month">By month</a><a href="#actions">Actions</a><a href="#catalysts">Catalysts</a><a href="#also-checked">Also monitored</a><a href="#filings">Filings</a>
</div></nav>
<main>
<div class="kpis">
<div class="kpi"><div class="n neg">{down90}</div><div class="l">Downgrades, last 90 days</div></div>
<div class="kpi"><div class="n neg">{len(neg)}</div><div class="l">On downgrade / negative trend</div></div>
<div class="kpi"><div class="n">{len(pe)} <span style="font-size:14px;color:var(--muted)">of {len(wl)}</span></div><div class="l">PE / private-capital owned</div></div>
<div class="kpi"><div class="n neg">{len(pe_neg)} <span style="font-size:14px;color:var(--muted)">of {len(pe)}</span></div><div class="l">PE-owned on negative trend</div></div>
<div class="kpi"><div class="n">{e(fmt_date(latest))}</div><div class="l">Latest rating action</div></div>
</div>
{summary}

<div class="grid2">
<section id="ownership">
<h2>By ownership</h2>
<table>
<colgroup><col><col style="width:14%"><col style="width:14%"><col style="width:14%"><col style="width:14%"></colgroup>
<thead><tr><th>Ownership</th><th class="num">Names</th><th class="num">Down&shy;grade</th><th class="num">Neg.</th><th class="num">Other</th></tr></thead>
<tbody>{own_rows}</tbody></table>
<p class="note" style="margin-top:8px"><span class="pe" style="margin:0 4px 0 0">PE</span> PE / alt-manager or private-investor controlled.</p>
</section>
<section id="by-month">
<h2>Rating actions by month</h2>
<div class="legend"><span><span class="sw" style="background:var(--neg)"></span>Downgrades</span><span><span class="sw" style="background:#9fb0c4"></span>Outlook, watch and other actions</span></div>
{chart(actions, cls='chart-d')}{chart(actions, W=380, H=230, cls='chart-m', lab_fmt='%b')}
</section>
</div>

{pri_sec}

{chk_sec}



<section id="actions">
<h2>Rating actions</h2>
<div class="tw"><table class="wide">
<colgroup><col style="width:10%"><col style="width:20%"><col style="width:9%"><col style="width:13%"><col style="width:18%"><col></colgroup>
<thead><tr><th>Date</th><th>Insurer</th><th>Agency</th><th>Action</th><th>Rating change / outlook</th><th>Driver / source</th></tr></thead>
<tbody>{act_rows}</tbody></table></div>
</section>

<section id="catalysts">
<h2>Catalysts</h2>
<div class="tw"><table class="wide">
<colgroup><col style="width:10%"><col style="width:11%"><col style="width:42%"><col></colgroup>
<thead><tr><th>Date</th><th>Type</th><th>Item</th><th>What to watch / source</th></tr></thead>
<tbody>{cat_rows}</tbody></table></div>
</section>

{fil_sec}

<footer>Compiled from public rating-agency announcements, statutory filings and news reports, each linked at its row. Ownership reflects the controlling holder as publicly reported. For information only; not investment advice. Ratings can change after the time shown above.</footer>
</main>
</body>
</html>
"""


if __name__ == "__main__":
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    ex_path = ROOT / "extras.json"
    extras = json.loads(ex_path.read_text(encoding="utf-8")) if ex_path.exists() else {}
    (ROOT / "index.html").write_text(build(data, extras), encoding="utf-8")
    print(f"Built index.html: {len(data['watchlist'])} insurers, {len(data['actions'])} actions, {len(data['catalysts'])} catalysts")
    sys.exit(0)
