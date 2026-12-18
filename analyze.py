#!/usr/bin/env python3
"""Reproduce the Hold2 Grok Bot weekly usage study from the sanitized CSVs.

Python 3.9+ standard library only.  Run:  python3 analyze.py
Reads config.sanitized.json and data/*.csv, writes summary.json, prints Markdown tables.

Method (same rules the live study at https://hold2llc.com/usage-study uses):
  * Weekly cycles come from each source's reset schedule in config.sanitized.json.
  * "included tokens" = sum of total_tokens on rows whose usage_type is 'included'.
  * A week ran out when on_demand/credits spillover (>= 1M tokens, after the first hour)
    starts, or, for seats with on-demand off, when included usage stops >= 12 h before
    the week ends, or when the week plateaus at 97% of its total with >= 1 day left.
    Tokens after run-out are not counted (countAfterRunOut = false).
  * Weeks are skipped if they contain the Nov 9 global free reset or if the CSV starts
    more than 12 h after the week began (partial coverage).
  * Meter readings: implied 100% cap = included tokens / meter %.  A week at >= 95%
    meter counts as finished.
  * Dollar value: each row priced at xAI list rates $0.50/M cached prompt, $2/M new
    prompt, $2/M cache write, $6/M completion (the rates that xAI's own
    'Pricing Contracted' charges reproduce on on-demand grok-bot rows, and that the
    'list_value_usd' column of community-2-team-ultra reproduces exactly).
"""
import csv, json, os, statistics, sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
UTC = timezone.utc
DAY = 86400.0
HOUR = 3600.0
METER_DONE_PCT = 0.95
LIST = {'cached': 0.50, 'prompt': 2.00, 'cache_write': 2.00, 'completion': 6.00}  # USD per 1M tokens

def P(s):
    s = s.strip()
    if s.endswith('Z'):
        s = s[:-1] + '+00:00'
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d.timestamp()

def iso(t):
    return datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')

def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0

def load(src):
    ev = []
    with open(os.path.join(HERE, src['file']), newline='', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            t = P(r['event_time_utc'])
            tok = int(num(r['total_tokens']))
            comp = [r['cached_prompt_tokens'], r['prompt_tokens'], r['cache_write_tokens'], r['completion_tokens']]
            if all(c == '' for c in comp):
                lv = None  # hourly-total rows: no token-type split, so no list value
            else:
                cp, p, cw, c = (num(x) for x in comp)
                lv = (cp * LIST['cached'] + p * LIST['prompt'] + cw * LIST['cache_write'] + c * LIST['completion']) / 1e6
            share = None
            if lv is not None and tok > 0:
                share = cp / tok
            ev.append({'t': t, 'ut': r['usage_type'], 'tok': tok, 'lv': lv,
                       'cp': num(comp[0]) if comp[0] != '' else None,
                       'model': r['model']})
    ev.sort(key=lambda e: e['t'])
    return ev

def week_starts(src, first, last):
    rs = src['reset']; out = []
    if 'weekly' in rs:
        w = rs['weekly']; tz = ZoneInfo(w['tz']); hh, mm = map(int, w['time'].split(':'))
        want = w['weekday']  # 0 = Monday ... 6 = Sunday
        d = datetime.fromtimestamp(first, tz).date()
        while d.weekday() != want:
            d -= timedelta(days=1)
        def at(day):
            return datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz).timestamp()
        if at(d) > first:
            d -= timedelta(days=7)
        while at(d) <= last:
            n = d + timedelta(days=7)
            out.append((at(d), at(n))); d = n
    else:
        st = [P(x) for x in rs['starts']]
        ends = [P(x) for x in rs.get('cycleEnds', [])]
        for i, s in enumerate(st):
            if i < len(ends):
                e = ends[i]
            elif i + 1 < len(st):
                e = st[i + 1]
            else:
                e = s + 7 * DAY
            out.append((s, e))
        if rs.get('thenEveryDays'):
            s = st[-1] + 7 * DAY
            while s <= last:
                out.append((s, s + 7 * DAY)); s += 7 * DAY
    return out[:src.get('max_weeks', 999)]

def sharing_for(src, s):
    v = src.get('data_sharing', 'unknown')
    for x in sorted(src.get('data_sharing_from', []), key=lambda x: P(x['since'])):
        if P(x['since']) <= s:
            v = x['value']
    return v

def r4(x): return None if x is None else round(x, 4)
def B(x): return None if x is None else round(x / 1e9, 4)

def compute(cfg):
    R = cfg['rules']
    meters = {(m['source_id'], m['cycle_start']): m['pct'] for m in cfg['meters']}
    weeks, sources = [], []
    for src in cfg['sources']:
        ev = load(src)
        sources.append({'source_id': src['source_id'], 'file': src['file'], 'plan': src['plan'],
                        'data_sharing': src.get('data_sharing'), 'rows': len(ev),
                        'first_event_utc': iso(ev[0]['t']), 'last_event_utc': iso(ev[-1]['t'])})
        types = set(src.get('usage_types', ['included']))
        first, last = ev[0]['t'], ev[-1]['t']
        for s, e in week_starts(src, first, last):
            wev = [x for x in ev if s <= x['t'] < e]
            if not wev:
                continue
            if any((lambda t: s <= t + 12 * HOUR and t < e)(P(d + 'T00:00:00Z')) for d in src.get('exclude_weeks_containing', [])):
                continue
            if (first - s) / HOUR > R['minCoverageStartHours']:
                continue
            inc = [x for x in wev if x['ut'] in types]
            spill = [x for x in wev if x['ut'] not in types and x['ut'] in ('on_demand', 'credits') and x['tok'] > 0
                     and (x['t'] - s) >= R.get('spilloverGraceHours', 0) * HOUR]
            exh = None
            if src['on_demand'] == 'on' and spill and sum(x['tok'] for x in spill) >= R['spilloverMinTokens']:
                exh = spill[0]['t']
            elif src['on_demand'] == 'off' and inc:
                li = inc[-1]['t']
                if ((e - li) / HOUR >= R['onDemandOffGapHours'] and last >= e - HOUR) or \
                   ((last > li and not any(li < x['t'] < e for x in ev)) and last >= e):
                    exh = li
                elif (e - li) / HOUR >= R['onDemandOffGapHours'] and last >= e:
                    exh = li
            exh_plateau = None
            if inc and last >= e and R.get('plateauShare'):
                tot_all = sum(x['tok'] for x in inc); run = 0; t97 = None
                for x in inc:
                    run += x['tok']
                    if run >= R['plateauShare'] * tot_all:
                        t97 = x['t']; break
                if t97 is not None and (e - t97) / DAY >= R['plateauMinIdleDays'] and (exh is None or (exh - t97) / DAY >= R['plateauMinIdleDays']):
                    exh_plateau = t97
            if exh is not None and not R.get('countAfterRunOut', True):
                inc = [x for x in inc if x['t'] <= exh]
            total = sum(x['tok'] for x in inc)
            if exh_plateau is not None:
                exh = exh_plateau
            in_progress = last < e - 30 * 60 and exh is None
            pct = meters.get((src['source_id'], iso(s)))
            if in_progress and pct is None:
                continue
            have_lv = all(x['lv'] is not None for x in inc) and len(inc) > 0
            lv = sum(x['lv'] for x in inc) if have_lv else None
            cp = sum(x['cp'] for x in inc) if have_lv else None
            dflt = sum(x['tok'] for x in inc if x['model'] in ('grok-bot-default', '')) if have_lv else None
            w = {'source_id': src['source_id'], 'plan': src['plan'], 'data_sharing': sharing_for(src, s),
                 'outlier': bool(src.get('outlier')), 'cycle_start_utc': iso(s), 'cycle_end_utc': iso(e),
                 'cycle_days': round((e - s) / DAY, 3), 'included_tokens': total,
                 'included_list_value_usd': None if lv is None else round(lv, 2),
                 'cached_prompt_share': None if cp is None or total == 0 else round(cp / total, 4),
                 'grok_bot_default_share': None if dflt is None or total == 0 else round(dflt / total, 4),
                 'ran_out': exh is not None,
                 'days_to_run_out': None if exh is None else round((exh - s) / DAY, 3),
                 'status': 'finished', 'meter_pct': pct,
                 'weekly_cap_tokens': total, 'weekly_cap_usd': None if lv is None else round(lv, 2),
                 'cap_basis': 'observed included tokens'}
            if pct is not None:
                cap = total / pct
                w['status'] = 'live' if in_progress else 'projected'
                w['observed_days'] = round(((inc[-1]['t'] if inc else s) - s) / DAY, 3)
                w['projected_cap_tokens'] = round(cap)
                w['projected_cap_usd'] = None if lv is None else round(lv / pct, 2)
                w['weekly_cap_tokens'] = round(cap)
                w['weekly_cap_usd'] = w['projected_cap_usd']
                w['cap_basis'] = 'projected from meter %'
                if pct >= METER_DONE_PCT:
                    w['status'] = 'finished'; w['ran_out'] = True
                    w['days_to_run_out'] = round(min((inc[-1]['t'] - s) / DAY / pct, (e - s) / DAY), 3)
                    w['cap_basis'] = 'meter >= 95%: counted finished (tokens / meter %)'
            weeks.append(w)
    return sources, weeks

def median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None

def grp(ws):
    caps = [w['weekly_cap_tokens'] for w in ws]
    usd = [w['weekly_cap_usd'] for w in ws if w['weekly_cap_usd'] is not None]
    return {'n': len(ws), 'weeks': [f"{w['source_id']} {w['cycle_start_utc'][:10]}" for w in ws],
            'median_cap_tokens': median(caps), 'min_cap_tokens': min(caps) if caps else None, 'max_cap_tokens': max(caps) if caps else None,
            'mean_cap_tokens': round(statistics.mean(caps)) if caps else None,
            'median_cap_usd': round(median(usd), 2) if usd else None, 'min_cap_usd': round(min(usd), 2) if usd else None,
            'max_cap_usd': round(max(usd), 2) if usd else None}

def ratio(a, b):
    return None if not a or not b else round(a / b, 3)

def main():
    cfg = json.load(open(os.path.join(HERE, 'config.sanitized.json')))
    sources, weeks = compute(cfg)
    pm = cfg['planMultiple']; mult = pm['ultra'] / pm['super']
    fin = [w for w in weeks if w['status'] == 'finished']
    ultra_fin = [w for w in fin if w['plan'] == 'ultra' and not w['outlier']]
    super_fin = [w for w in fin if w['plan'] == 'super']
    on = [w for w in ultra_fin if w['data_sharing'] == 'on']
    off = [w for w in ultra_fin if w['data_sharing'] == 'off']
    unk = [w for w in ultra_fin if w['data_sharing'] == 'unknown']
    sup = grp(super_fin)
    scaled = None if sup['median_cap_tokens'] is None else sup['median_cap_tokens'] * mult
    scaled_usd = None if sup['median_cap_usd'] is None else sup['median_cap_usd'] * mult

    # Same-account Super vs Ultra (community-3 and community-4 each used both plans)
    same = []
    for acct in ('community-3', 'community-4'):
        su = [w for w in super_fin if w['source_id'] == acct + '-super']
        ul_fin = [w for w in fin if w['source_id'] == acct + '-ultra']
        ul_all = [w for w in weeks if w['source_id'] == acct + '-ultra']
        s_med = median([w['weekly_cap_tokens'] for w in su])
        entry = {'account': acct, 'super_finished_weeks': len(su), 'super_median_cap_tokens': s_med,
                 'super_median_cap_usd': median([w['weekly_cap_usd'] for w in su]),
                 'ultra_weeks': [{'cycle_start_utc': w['cycle_start_utc'], 'status': w['status'], 'data_sharing': w['data_sharing'],
                                  'cap_tokens': w['weekly_cap_tokens'], 'cap_usd': w['weekly_cap_usd'], 'cap_basis': w['cap_basis'],
                                  'ratio_vs_own_super_median': ratio(w['weekly_cap_tokens'], s_med),
                                  'ratio_usd_vs_own_super_median': ratio(w['weekly_cap_usd'], median([x['weekly_cap_usd'] for x in su]))}
                                 for w in ul_all],
                 'expected_ultra_tokens_at_published_multiple': None if s_med is None else round(s_med * mult)}
        same.append(entry)

    g_on, g_off, g_unk = grp(on), grp(off), grp(unk)
    ds = {'ultra_finished_on': g_on, 'ultra_finished_off': g_off, 'ultra_finished_unknown': g_unk,
          'on_vs_off_median_tokens_ratio': ratio(g_on['median_cap_tokens'], g_off['median_cap_tokens']),
          'off_shortfall_vs_on_median_tokens_pct': None if not g_on['median_cap_tokens'] else round(100 * (1 - g_off['median_cap_tokens'] / g_on['median_cap_tokens']), 1),
          'on_vs_off_median_usd_ratio': ratio(g_on['median_cap_usd'], g_off['median_cap_usd']),
          'off_shortfall_vs_on_median_usd_pct': None if not g_on['median_cap_usd'] else round(100 * (1 - g_off['median_cap_usd'] / g_on['median_cap_usd']), 1),
          'every_on_week_above_every_off_week': bool(on and off and min(w['weekly_cap_tokens'] for w in on) > max(w['weekly_cap_tokens'] for w in off))}
    # Same-account OFF -> ON test on hold2llc
    h_off = [w for w in fin if w['source_id'] == 'hold2llc' and w['data_sharing'] == 'off']
    h_on = [w for w in weeks if w['source_id'] == 'hold2llc' and w['data_sharing'] == 'on']
    wt_on = [w for w in fin if w['source_id'] == 'warrtalon']
    ds['hold2llc_same_account_test'] = {
        'off_finished_weeks': len(h_off), 'off_mean_cap_tokens': round(statistics.mean([w['weekly_cap_tokens'] for w in h_off])) if h_off else None,
        'off_mean_cap_usd': round(statistics.mean([w['weekly_cap_usd'] for w in h_off]), 2) if h_off else None,
        'on_weeks': [{'cycle_start_utc': w['cycle_start_utc'], 'status': w['status'], 'meter_pct': w['meter_pct'], 'observed_days': w.get('observed_days'),
                      'included_tokens_so_far': w['included_tokens'], 'projected_cap_tokens': w.get('projected_cap_tokens'), 'projected_cap_usd': w.get('projected_cap_usd')} for w in h_on],
        'warrtalon_on_finished_mean_cap_tokens': round(statistics.mean([w['weekly_cap_tokens'] for w in wt_on])) if wt_on else None,
        'warrtalon_on_finished_mean_cap_usd': round(statistics.mean([w['weekly_cap_usd'] for w in wt_on]), 2) if wt_on else None}
    t = ds['hold2llc_same_account_test']
    if h_on and t['off_mean_cap_tokens'] and h_on[0].get('projected_cap_tokens'):
        t['on_projection_vs_off_mean_ratio'] = ratio(h_on[0]['projected_cap_tokens'], t['off_mean_cap_tokens'])

    summary = {
        'generated_from': {'config': 'config.sanitized.json', 'data': 'data/*.csv'},
        'live_charts': 'https://hold2llc.com/grok-usage/',
        'published_plan_multiple': {'ultra': pm['ultra'], 'super': pm['super'], 'ultra_over_super': round(mult, 4)},
        'list_rates_usd_per_million': LIST,
        'sources': sources,
        'total_rows': sum(s['rows'] for s in sources),
        'weeks': weeks,
        'super_finished': sup,
        'super_median_scaled_to_ultra_tokens': None if scaled is None else round(scaled),
        'super_median_scaled_to_ultra_usd': None if scaled_usd is None else round(scaled_usd, 2),
        'ultra_finished_vs_scaled_super': {
            'on_median_over_scaled_super': ratio(g_on['median_cap_tokens'], scaled),
            'off_median_over_scaled_super': ratio(g_off['median_cap_tokens'], scaled),
            'on_median_usd_over_scaled_super_usd': ratio(g_on['median_cap_usd'], scaled_usd),
            'off_median_usd_over_scaled_super_usd': ratio(g_off['median_cap_usd'], scaled_usd)},
        'same_account_super_vs_ultra': same,
        'data_sharing': ds,
    }
    json.dump(summary, open(os.path.join(HERE, 'summary.json'), 'w'), indent=2)
    print_md(summary)

def fB(x): return '-' if x is None else f'{x / 1e9:.3f}B'
def fU(x): return '-' if x is None else f'${x:,.0f}'
def fP(x): return '-' if x is None else f'{100 * x:.0f}%'
def fS(x): return '-' if x is None else f'{100 * x:.1f}%'

def print_md(S):
    print('## Sources\n')
    print('| source | plan | rows | first event (UTC) | last event (UTC) |\n|---|---|---:|---|---|')
    for s in S['sources']:
        print(f"| {s['source_id']} | {s['plan']} | {s['rows']:,} | {s['first_event_utc']} | {s['last_event_utc']} |")
    print(f"\nTotal rows: {S['total_rows']:,}\n")
    print('## Weekly cycles\n')
    print('| source | plan | sharing | cycle start (UTC) | status | included tokens | list value | meter | weekly cap tokens | weekly cap $ | cached share | cap basis |\n|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---|')
    for w in S['weeks']:
        print(f"| {w['source_id']} | {w['plan']} | {w['data_sharing']} | {w['cycle_start_utc']} | {w['status']} | {fB(w['included_tokens'])} | {fU(w['included_list_value_usd'])} | {fP(w['meter_pct'])} | {fB(w['weekly_cap_tokens'])} | {fU(w['weekly_cap_usd'])} | {fS(w['cached_prompt_share'])} | {w['cap_basis']} |")
    d = S['data_sharing']
    print('\n## Super vs Ultra (published multiple %.2fx)\n' % S['published_plan_multiple']['ultra_over_super'])
    s = S['super_finished']
    print(f"Super finished weeks: n={s['n']}, median cap {fB(s['median_cap_tokens'])} ({fU(s['median_cap_usd'])}), range {fB(s['min_cap_tokens'])}-{fB(s['max_cap_tokens'])}")
    print(f"Super median x {S['published_plan_multiple']['ultra_over_super']:.2f} = {fB(S['super_median_scaled_to_ultra_tokens'])} ({fU(S['super_median_scaled_to_ultra_usd'])})")
    for k, lab in (('ultra_finished_on', 'Ultra sharing ON'), ('ultra_finished_off', 'Ultra sharing OFF'), ('ultra_finished_unknown', 'Ultra sharing unknown')):
        g = d[k]
        print(f"{lab}: n={g['n']}, median {fB(g['median_cap_tokens'])} ({fU(g['median_cap_usd'])}), range {fB(g['min_cap_tokens'])}-{fB(g['max_cap_tokens'])}")
    u = S['ultra_finished_vs_scaled_super']
    print(f"Ultra ON median / scaled Super = {u['on_median_over_scaled_super']} (dollars {u['on_median_usd_over_scaled_super_usd']}); Ultra OFF median / scaled Super = {u['off_median_over_scaled_super']} (dollars {u['off_median_usd_over_scaled_super_usd']})")
    for e in S['same_account_super_vs_ultra']:
        print(f"\n{e['account']}: Super median {fB(e['super_median_cap_tokens'])} over {e['super_finished_weeks']} finished weeks -> expected Ultra at 3.33x = {fB(e['expected_ultra_tokens_at_published_multiple'])}")
        for w in e['ultra_weeks']:
            print(f"  Ultra {w['cycle_start_utc']} ({w['status']}, sharing {w['data_sharing']}): {fB(w['cap_tokens'])} ({fU(w['cap_usd'])}) = {w['ratio_vs_own_super_median']}x own Super ({w['cap_basis']})")
    print('\n## Data Sharing ON vs OFF (finished Ultra weeks)\n')
    print(f"ON median {fB(d['ultra_finished_on']['median_cap_tokens'])} ({fU(d['ultra_finished_on']['median_cap_usd'])}) vs OFF median {fB(d['ultra_finished_off']['median_cap_tokens'])} ({fU(d['ultra_finished_off']['median_cap_usd'])}); OFF is {d['off_shortfall_vs_on_median_tokens_pct']}% lower in tokens, {d['off_shortfall_vs_on_median_usd_pct']}% lower in dollars; every ON week above every OFF week: {d['every_on_week_above_every_off_week']}")
    t = d['hold2llc_same_account_test']
    print(f"hold2llc OFF finished weeks: {t['off_finished_weeks']}, mean {fB(t['off_mean_cap_tokens'])} ({fU(t['off_mean_cap_usd'])}); warrtalon ON finished mean {fB(t['warrtalon_on_finished_mean_cap_tokens'])} ({fU(t['warrtalon_on_finished_mean_cap_usd'])})")
    for w in t['on_weeks']:
        print(f"hold2llc ON week {w['cycle_start_utc']} ({w['status']}): {fB(w['included_tokens_so_far'])} at meter {fP(w['meter_pct'])} on day {w['observed_days']} -> projected {fB(w['projected_cap_tokens'])} ({fU(w['projected_cap_usd'])}); projection / OFF mean = {t.get('on_projection_vs_off_mean_ratio')}")

if __name__ == '__main__':
    main()
