#!/usr/bin/env python3
"""
Supply outlook par bassin, au meme format, et outlook general qui les assemble.

  data/outlook_no.json      Norvege : generations, croissance (TGC), gros calibres (data/generations.json, gen_outlook.json,
                            six_stock.json, registre de biomasse)
  data/outlook_cl.json      Chili : saumon atlantique a part du coho ; wellboats, douanes par calibre, aliment Aquabench
  data/outlook_gb.json      Ecosse : repris de data/scotland_outlook.json (page detaillee scotland-outlook.html)
  data/outlook_global.json  tous bassins (own_supply.json pour les bassins sans page)

Trame commune : headline, tiles, summary, charts (l'an dernier / au rythme actuel / autre hypothese), last_year,
drivers (ce qui peut faire basculer la prevision), sections (tableaux de detail), links (retro-liens).

    python3 scripts/build_outlooks.py
"""
import calendar
import collections
import datetime as dt
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'data')
L = lambda f: json.load(open(os.path.join(D, f), encoding='utf-8'))
MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
ml = lambda k: f"{MN[int(str(k)[4:6]) - 1]} {str(k)[:4]}"
pc = lambda a, b: 100 * (a / b - 1) if b else 0
sg = lambda v, d=0: f"{v:+.{d}f} %"
SER3 = [['same period last year', '#c9d6cd'], ['growth advance kept (central)', '#0d5a44'], ['growth back to normal', '#e8a13a']]


def norway():
    G, O, S6, OWN = L('generations.json'), L('gen_outlook.json'), L('six_stock.json'), L('own_supply.json')['basins']['NO']
    sc = G['volume']['scenarios']; st = G['state']; reg = G['meta']['register']
    idx = lambda name: {r['k']: r for r in sc[name]}
    C, F = idx('central'), idx('fade')
    ks = sorted(C)
    two = ks[:2]; yq = int(str(ks[0])[:4]) + 1; q1 = [k for k in ks if str(k).startswith(str(yq)) and int(str(k)[4:]) <= 3]
    agg = lambda X, kk, f: sum(X[k][f] for k in kk)
    def groups(kk):
        return [{'label': 'All sizes', 'vals': [agg(C, kk, 'ly'), agg(C, kk, 'tot'), agg(F, kk, 'tot')]},
                {'label': '5 kg+', 'vals': [agg(C, kk, 'ly5'), agg(C, kk, 'kt5'), agg(F, kk, 'kt5')]},
                {'label': '6 kg+', 'vals': [agg(C, kk, 'ly6'), agg(C, kk, 'kt6'), agg(F, kk, 'kt6')]}]
    g2, gq = groups(two), groups(q1)
    # biologie : mortalite mensuelle moyenne janv.-mois du registre, par annee ; TGC aout-octobre
    rec = L('data.json')['records']; lastm = reg % 100
    A = collections.defaultdict(lambda: [0.0, 0.0])
    for x in rec:
        if x['month'] <= lastm:
            a = A[x['year']]; a[0] += x['dodfisk_stk'] or 0; a[1] += x['behfisk_stk'] or 0
    mort = {y: 100 * a[0] / a[1] for y, a in A.items() if a[1] and y >= 2019}
    T = collections.defaultdict(list)
    for x in S6['stocks']:
        if x['k'] % 100 in (8, 9, 10) and x.get('tgc'):
            T[x['k'] // 100].append(x['tgc'])
    tgc = {y: sum(v) / len(v) for y, v in T.items()}
    Y = reg // 100
    m_now = mort[Y]; m_norm = sum(v for y, v in mort.items() if y < Y) / (len(mort) - 1)
    t_now = tgc[Y]; t_norm = sum(v for y, v in tgc.items() if y < Y) / (len(tgc) - 1)
    fish = st['old']['n'] + st['new']['n']
    per_tenth = fish * 0.001 * st['old']['hw'] * 0.888          # kt par mois pour 0,1 point de mortalite mensuelle
    back = (m_norm - m_now) / 0.1 * per_tenth
    f6 = S6['forecast'][0]
    fac = {f['id']: f for f in G['factors']}
    summary = [
        f"Norway harvests about {OWN['e2026']:.0f} kt gutted in {Y} ({sg(OWN['chg2026'])}) and our projection for {Y + 1} is {OWN['c2027']:.0f} kt ({sg(OWN['chg2027'], 1)}, range {sg(OWN['lo'])} to {sg(OWN['hi'])}). The tonnes matter less than the sizes: the fish are bigger than a year ago.",
        f"{Y} was an exceptional year for biology, and that is the first thing to watch. Mortality ran at {m_now:.2f} % of the fish a month from January to {MN[lastm - 1]}, against {m_norm:.2f} % on average since 2019 (never under {min(v for y, v in mort.items() if y < Y):.2f} %). Growth per degree-day from August to October was {t_now:.2f} against {t_norm:.2f} ({sg(pc(t_now, t_norm))}), the best of the series. The projection assumes this advance is partly kept; a normal year would give less.",
        f"Next two months ({ml(two[0])[:3]}–{ml(two[1])}): about {g2[0]['vals'][1]:.0f} kt gutted ({sg(pc(g2[0]['vals'][1], g2[0]['vals'][0]))} on a year), of which 5 kg+ {g2[1]['vals'][1]:.0f} kt ({sg(pc(g2[1]['vals'][1], g2[1]['vals'][0]))}) and 6 kg+ {g2[2]['vals'][1]:.0f} kt ({sg(pc(g2[2]['vals'][1], g2[2]['vals'][0]))}).",
        f"Next quarter (Q1 {yq}): about {gq[0]['vals'][1]:.0f} kt ({sg(pc(gq[0]['vals'][1], gq[0]['vals'][0]))}); 5 kg+ {gq[1]['vals'][1]:.0f} kt ({sg(pc(gq[1]['vals'][1], gq[1]['vals'][0]))}), 6 kg+ {gq[2]['vals'][1]:.0f} kt ({sg(pc(gq[2]['vals'][1], gq[2]['vals'][0]))}). If growth falls back to normal: 5 kg+ {gq[1]['vals'][2]:.0f} kt ({sg(pc(gq[1]['vals'][2], gq[1]['vals'][0]))}), 6 kg+ {gq[2]['vals'][2]:.0f} kt ({sg(pc(gq[2]['vals'][2], gq[2]['vals'][0]))}). Either way more big fish than last winter; the question is how many more.",
        f"The generation being harvested (G{G['meta']['old']}) has {st['old']['n']:.0f} M fish left against {st['old_ly']['n']:.0f} M a year ago ({sg(pc(st['old']['n'], st['old_ly']['n']))}) but they weigh {st['old']['w']:.2f} kg against {st['old_ly']['w']:.2f}: fewer fish, bigger fish, and a stock of 5 kg+ of {O['state']['old_b5']:.0f} kt against {O['state']['old_b5_ly']:.0f}. The next one (G{G['meta']['new']}) has {st['new']['n']:.0f} M fish ({sg(pc(st['new']['n'], st['new_ly']['n']), 1)}) at {st['new']['w']:.2f} kg against {st['new_ly']['w']:.2f}.",
    ]
    last_year = [
        f"A year ago, at the end of {MN[lastm - 1]} {Y - 1}: {st['old_ly']['n']:.0f} M fish left in the generation being harvested at {st['old_ly']['w']:.2f} kg, with {O['state']['old_b5_ly']:.0f} kt of 5 kg+ in the sea; growth per degree-day {G['tgc']['old_ly_3m']:.2f}; mortality {O['state']['old_mort_ly']:.2f} % a month.",
        "What happened then: growth accelerated through the winter and the harvest of 5 kg+ from October to March came out at 312 kt against 224 kt forecast from the September register. The big fish arrived earlier and in larger numbers than the stock suggested, and the spring shortage of big fish that came every year until 2024 did not happen (5 kg+ held at 99 % of the winter level).",
        f"Why it could repeat: the same engine is running harder. Growth per degree-day is {G['tgc']['old_3m']:.2f} against {G['tgc']['old_ly_3m']:.2f} a year ago, mortality {O['state']['old_mort']:.2f} % a month against {O['state']['old_mort_ly']:.2f} %, lice lower ({fac['lice_mid']['now']} in zones 4–7 against {fac['lice_mid']['ly']}).",
        f"Why it could be less: there are {abs(pc(st['old']['n'], st['old_ly']['n'])):.0f} % fewer fish left in the generation, the harvest pace is already higher ({fac['pace']['now']} of the stock taken in three months against {fac['pace']['ly']}), and the sea was colder: {fac['temp']['now'].replace('(', '').replace(')', '')}. A year this good for biology has no precedent in the series: the forecast of big fish is at the edge of what the model has seen (growth {S6['out_of_history']['tgc_vs_normal']:.2f} × normal, past range {S6['out_of_history']['past_range']['tgc_rel'][0]:.2f}–{S6['out_of_history']['past_range']['tgc_rel'][1]:.2f}).",
    ]
    drivers = [
        ['down', 'Biology back to normal', f"If mortality returns from {m_now:.2f} % to its usual {m_norm:.2f} % a month, about {back:.0f} kt less to harvest each month ({back * 12:.0f} kt over a year, {100 * back * 12 / (OWN['c2027']):.0f} % of the harvest). Winter ulcers (January–March) and the first lice of spring are the two places it would show first."],
        ['down', 'Growth advance fading', f"The projection keeps part of the growth advance. If it fades, Q1 {yq} loses {gq[1]['vals'][1] - gq[1]['vals'][2]:.0f} kt of 5 kg+ and {gq[2]['vals'][1] - gq[2]['vals'][2]:.0f} kt of 6 kg+ against the central case. The figure to read in the next register: growth per degree-day of G{G['meta']['new']}, now {G['tgc']['new_3m']:.2f} against {G['tgc']['new_ly_3m']:.2f}."],
        ['up', 'A wave of 6 kg+ in spring', f"If the advance holds, 6 kg+ from April to July {yq} would be +9 % to +30 % on {Y}: more than the market took this year. The risk for prices is too many big fish, not too few."],
        ['timing', 'Reservoir emptying sooner', f"G{G['meta']['old']} is harvested faster because it is heavier. Fewer fish left ({st['old']['n']:.0f} M) means the tail of the generation in spring is thinner: watch the fish left at the next register (about 87 M expected)."],
        ['down', 'Lice and forced harvests in summer ' + str(yq), f"Lice were low in {Y} ({fac['lice_north']['now']} in the north against {fac['lice_north']['ly']}). A normal lice year brings treatments that stop growth and early harvests of small fish, mostly July–October."],
        ['either', 'Sea temperature', f"Autumn was {fac['temp']['now'].split('(')[1].rstrip(')')}. A mild winter adds growth; the 6 kg+ forecast with today's anomaly kept is {f6['fcst_if_anomaly_persists']:.0f} kt for {f6['span']} against {f6['fcst']:.0f} kt."],
    ]
    fz = lambda v, d: '—' if v is None else f'{v:.{d}f}'
    zones = [[f"Zone {z['po']}", fz(z['n'], 1), fz(z['n_ly'], 1), fz(z['w'], 2), fz(z['w_ly'], 2), fz(z['b5'], 1), fz(z['b5_ly'], 1), fz(z['tgc'], 2), fz(z['tgc_ly'], 2)] for z in G['zones']]
    bio = [[str(y), f"{mort[y]:.2f}", f"{tgc.get(y, 0):.2f}"] for y in sorted(mort)]
    return {'basin': 'no', 'name': 'Norway', 'meta': {'updated': G['meta']['generated'], 'data_to': f"biomass register to {G['meta']['register_label']}", 'next': 'November register, early January'},
            'headline': {'label': f'Harvest {Y + 1}, thousand tonnes gutted', 'value': OWN['c2027'], 'change': OWN['chg2027'], 'cur': OWN['e2026'], 'cur_label': f'{Y} estimate',
                         'range': [OWN['c2027'] / (1 + OWN['chg2027'] / 100) * (1 + OWN['lo'] / 100), OWN['c2027'] / (1 + OWN['chg2027'] / 100) * (1 + OWN['hi'] / 100)]},
            'tiles': [[f"5 kg+ Q1 {yq}", f"{gq[1]['vals'][1]:.0f} kt", sg(pc(gq[1]['vals'][1], gq[1]['vals'][0]))], [f"6 kg+ Q1 {yq}", f"{gq[2]['vals'][1]:.0f} kt", sg(pc(gq[2]['vals'][1], gq[2]['vals'][0]))],
                      ['Mortality a month', f"{m_now:.2f} %", f"{m_norm:.2f} % usual"], ['Growth (TGC)', f"{t_now:.2f}", f"{t_norm:.2f} usual"]],
            'summary': summary,
            'charts': [{'title': f"Next two months · {ml(two[0])[:3]}–{ml(two[1])}, thousand tonnes gutted", 'series': SER3, 'groups': g2},
                       {'title': f"Next quarter · Q1 {yq}, thousand tonnes gutted", 'series': SER3, 'groups': gq,
                        'note': "Green: the generation keeps most of its growth advance. Orange: growth per degree-day falls back to the usual level. Sizes are estimated from average weights by zone and generation."}],
            'last_year': last_year, 'drivers': drivers,
            'sections': [{'title': f"Generation G{G['meta']['old']} by production zone", 'cols': ['', 'fish M', 'yr ago', 'kg', 'yr ago', '5 kg+ kt', 'yr ago', 'TGC', 'yr ago'], 'rows': zones},
                         {'title': 'How unusual this year is', 'cols': ['Year', f'mortality % a month, Jan–{MN[lastm - 1]}', 'growth (TGC), Aug–Oct'], 'rows': bio}],
            'links': [['Generations', 'production.html#generations'], ['6 kg+ in the sea', 'production.html#six'], ['Fish health', 'production.html#health'], ['Wellboats', 'production.html#wellboats'], ['Sea temperature', 'sea-temperature.html']],
            'method': 'Zone-by-generation simulation from the biomass register (growth = usual growth per degree-day at that weight and month × the generation\'s own advance × expected temperature; harvest = usual share of the stock at that weight). Run from this month and from the same month a year earlier; the ratio is applied to last year\'s actual harvest.'}



def barrios_cl():
    """Chili par barrio (data/chile_barrios.json) : phrase de resume, facteur, tableaux. None si absent."""
    p = os.path.join(ROOT, 'data', 'chile_barrios.json')
    if not os.path.exists(p):
        return None
    B = json.load(open(p))
    MN_ = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    ml_ = lambda k: f"{MN_[int(k[5:]) - 1]} {k[:4]}"
    due = [d for d in B.get('due', []) if d['months_to_rest'] <= 6 and (d.get('last_t') or 0) >= 1000]
    if not due:
        return None
    tot = sum(d['last_t'] for d in due) / 1000
    reg = {}
    for d in due:
        reg[d['region']] = reg.get(d['region'], 0) + d['last_t'] / 1000
    big = sorted(due, key=lambda d: -d['last_t'])[:3]
    P = B['projection']; n6, yb = sum(P['next6'].values()) / 1000, sum(P['year_before'].values()) / 1000
    bt = B.get('backtest') or []
    err = [abs(sum(x['pred'].values()) / sum(x['real'].values()) - 1) * 100 for x in bt if sum(x['real'].values())]
    left = sum(d.get('left_t') or 0 for d in due) / 1000; known = sum(d['last_t'] for d in due if d.get('left_t') is not None) / 1000
    wk_now = dt.date.today().isocalendar(); recent = lambda w: bool(w) and (wk_now[0] * 52 + wk_now[1]) - (int(w[:4]) * 52 + int(w[6:])) <= 8
    seen = [d['id'] for d in due if recent(d.get('lice_week'))]
    summ = (f"Barrio by barrio (official fallowing calendar): {len(due)} farming areas have a compulsory rest starting between {ml_(due[0]['rest'][0])} and {ml_(due[-1]['rest'][0])}. "
            f"That is a deadline, not a stock: many farms close months before the rest. Their last cycle gave {tot:.0f} kt of Atlantic salmon ({', '.join(f'{r} {v:.0f}' for r, v in sorted(reg.items(), key=lambda x: -x[1]))}); "
            f"if each farm closes at the same point as last time, about {left:.0f} kt of the {known:.0f} kt we can date is still to close from now on, the rest is already out. "
            + (f"Fish are certainly still there in {', '.join(seen)}: farms of these barrios were on the official high-lice list in the last eight weeks. " if seen else '')
            + f"Cycles closing {ml_(P['months'][0])}–{ml_(P['months'][1])}: the barrios on that two-year rhythm closed {n6:.0f} kt two years ago against {yb:.0f} kt for the ones a year before ({(n6 / yb - 1) * 100:+.0f} %)"
            + (f"; applied to the past, this two-year rule was off by {min(err):.0f} to {max(err):.0f} % per half-year, so it gives a direction, not a volume." if err else '.'))
    drv = ['timing', 'Barrios due for their rest', f"{len(due)} farming areas rest in the next six months. On last cycle's timing about {left:.0f} kt is still to close there; what is left must come out before each date, and heat or algae can only bring it forward."]
    T = {}
    pt = os.path.join(ROOT, 'data', 'chile_barrio_sst.json')
    TS = json.load(open(pt)) if os.path.exists(pt) else None
    if TS:
        T = {z['id']: z for z in TS['acs']}
    sg1 = lambda v: '—' if v is None else ('+' if v >= 0 else '−') + f'{abs(v):.1f}'
    RG = {'Los Lagos': 'LL', 'Aysén': 'Ay', 'Magallanes': 'Mag'}
    rows = [[f"{d['id']} · {RG[d['region']]}", ml_(d['rest'][0]), f"{d['last_t'] / 1000:.1f}", ('—' if d.get('left_t') is None else f"{d['left_t'] / 1000:.1f}"), (d.get('lice_week') or '—')[2:].replace('-W', ' w') if recent(d.get('lice_week')) else '—', f"{d['stock']['fish'] / 1e6:.1f}" if (d.get('stock') or {}).get('fish') else '—',
             sg1((T.get(d['id']) or {}).get('anom')), sg1((T.get(d['id']) or {}).get('vs_ly')), (d['holders'] or ['—'])[0]] for d in due]
    st_fish = sum((d.get('stock') or {}).get('fish') or 0 for d in due)
    sec = {'title': 'Barrios to be emptied in the next six months · official fallowing calendar', 'cols': ['Barrio', 'rest starts', 'last cycle kt', 'still to close kt', 'fish seen', 'fish allowed M', 'sea vs normal °C', 'vs last yr', 'main holder'], 'rows': rows,
           'note': (f"Atlantic salmon. Last cycle = tonnes of the barrio's last closed cycles (Sernapesca, per farm, to {ml_(B['meta']['cycles_to'])}). Still to close = the part of that cycle which, two years ago, closed from this month onwards: the rest was already harvested at this point (— = last cycle not on the two-year rhythm, unknown). Fish seen = last week a farm of the barrio was on the official high-lice list (last eight weeks only): proof that fish are there; no entry proves nothing. Fish allowed = the ceiling Subpesca authorised for the cycle now at sea "
                    f"({st_fish / 1e6:.0f} M fish in these barrios): a maximum, not the number actually stocked. Sea = last seven days, satellite at 1 km inside the barrio's official outline. Barrios under 1 kt left out.")}
    extra = []
    if TS:
        R_ = TS['regions']; top = TS['acs'][:5]
        hot_due = [d['id'] for d in due if (T.get(d['id']) or {}).get('anom', 0) >= 2]
        summ += (f" Sea temperature inside the {len(TS['acs'])} barrios, week to {TS['meta']['to'][8:]} {MN_[int(TS['meta']['to'][5:7]) - 1]} (the Innovex method): "
                 + ', '.join(f"{r} {sg1(x['anom'])} °C on normal and {sg1(x['vs_ly'])} °C on last year" for r, x in R_.items())
                 + f"; {sum(x['over2'] for x in R_.values())} barrios are 2 °C or more above normal, led by {', '.join(z['id'] for z in top)}."
                 + (f" Among the barrios due to be emptied, those 2 °C or more above normal ({', '.join(hot_due)}) are the most likely to be harvested early." if hot_due else ''))
        extra = [{'title': 'Warmest barrios against normal · last seven days', 'cols': ['Barrio', 'region', 'sea °C', 'vs normal', 'vs last yr', 'rest starts'],
                  'rows': [[z['id'], z['region'], f"{z['t']:.1f}" if z.get('t') is not None else '—', sg1(z['anom']), sg1(z.get('vs_ly')),
                            next((ml_(a['next_rest'][0]) for a in B['acs'] if a['id'] == z['id'] and a.get('next_rest')), '—')] for z in TS['acs'][:15]],
                  'note': TS['meta']['note']}]
    S = B.get('stats') or {}
    rows2 = [[y, r, str(x['n']), f"{x['t'] / 1000:.0f}", f"{x['months']:.1f}", f"{x['t_per_centre'] / 1000:.1f}", f"{x['dead_per_t']:.0f}"] for y in sorted(S) for r, x in S[y].items()]
    sec2 = {'title': 'Closed cycles of Atlantic salmon by region · per farm', 'cols': ['Year closed', 'Region', 'farms', 'kt', 'months at sea', 'kt per farm', 'dead fish per t'], 'rows': rows2,
            'note': 'Sernapesca transparency files (Law 21.532), published by semester. Dead fish per tonne harvested: the lower the better.'}
    return summ, drv, [sec] + extra + [sec2]


def mur_txt():
    """Phrase sur la temperature des zones d'elevage chiliennes (MUR-NASA a 1 km), si les donnees existent."""
    p = os.path.join(ROOT, 'data', 'sst_mur.json')
    if not os.path.exists(p):
        return ''
    zs = [z for z in json.load(open(p)).get('zones', []) if z.get('basin') == 'CL' and z.get('w', {}).get('anom') is not None]
    if not zs:
        return ''
    sg2 = lambda v: ('+' if v >= 0 else '−') + f'{abs(v):.1f}'
    parts = []
    for z in zs:
        t = f"{z['label'].split(' · ')[1]} {sg2(z['w']['anom'])} °C"
        mo = z.get('month') or {}
        if mo.get('ly') is not None and mo.get('avg5') is not None:
            t += f" ({sg2(mo['t'] - mo['ly'])} on {mo['k'][:4] and int(mo['k'][:4]) - 1}, {sg2(mo['t'] - mo['avg5'])} on the five years before)"
        parts.append(t)
    return ' Farming areas at 1 km (NASA MUR, the Innovex source), last 7 days against normal: ' + ', '.join(parts) + '.'


def chile():
    W, OWN, CU, FE = L('chile_wellboats.json'), L('own_supply.json')['basins']['CL'], L('chile_customs.json'), L('chile_feed.json')['months']
    SD = W['species_same_days']; P = W.get('ll_projection')
    if not P:
        # pas de projection (debut de mois : moins de 7 jours d'escales) : on lit le dernier mois complet, compare au
        # meme mois un an plus tot, a partir des escales mensuelles par espece
        lastd = W['meta']['last'][:10]; Yl, ml_ = int(lastd[:4]), int(lastd[5:7])
        if int(lastd[8:10]) >= 7:
            P = {'month': lastd[:7], 'to_day': int(lastd[8:10])}
        else:
            Yp, mp = (Yl, ml_ - 1) if ml_ > 1 else (Yl - 1, 12)
            k0, k1 = f'{Yp}-{mp:02d}', f'{Yp - 1}-{mp:02d}'
            P = {'month': k0, 'to_day': calendar.monthrange(Yp, mp)[1]}
            SD = {sp: {r: {**SD[sp][r], 'month': W['species'][sp][r].get(k0, 0), 'month_ly': W['species'][sp][r].get(k1, 0)} for r in SD[sp]} for sp in SD}
    mon = P['month']; Y = int(mon[:4]); m = int(mon[5:])
    at = {r: SD['Atlantic'][r] for r in ('LL', 'AY', 'MA')}
    a_now, a_ly = sum(v['month'] for v in at.values()), sum(v['month_ly'] for v in at.values())
    a_ytd, a_ytd_ly = sum(v['ytd'] for v in at.values()), sum(v['ytd_ly'] for v in at.values())
    co = SD['Coho']['LL']
    LLs, EX = W['ll_species'], W['exports_species']
    k_ly = f'{Y - 1}-{m:02d}'; k_ly2 = f'{Y}-01' if m == 12 else f'{Y - 1}-{m + 1:02d}'
    ll_a = LLs['atlantic'].get(k_ly, 0) + LLs['atlantic'].get(k_ly2, 0); ll_c = LLs['coho'].get(k_ly, 0) + LLs['coho'].get(k_ly2, 0)
    ratio_a = a_now / a_ly; pace3 = 1 + OWN['last3'] / 100
    last_ex = max(EX['atlantic']); ly_ex = f"{int(last_ex[:4]) - 1}{last_ex[4:]}"
    # gros calibres a l'export (entier frais + congele, ramene au total)
    def big(k):
        mm = CU['months'].get(k)
        if not mm:
            return None
        t5 = t6 = 0
        for f in ('atlantic|fresh whole', 'atlantic|frozen whole'):
            v = mm['sizes'].get(f)
            if v and v['t_sized']:
                s = v['t'] / v['t_sized']; t5 += s * sum(v['hist_t'][4:]); t6 += s * sum(v['hist_t'][5:])
        return t5 / 1000, t6 / 1000
    kc = str(CU['meta']['last']); b_now, b_ly = big(kc), big(str(int(kc) - 100))
    fk = sorted(k for k, v in FE.items() if v.get('biomass_yoy_pct') is not None)[-1]; fv = FE[fk]
    feed_txt = ', '.join(f"{MN[int(k[5:]) - 1]} {FE[k]['yoy_pct']:+.1f} %" for k in sorted(FE) if k.startswith(str(Y)) and FE[k].get('yoy_pct') is not None)
    CAL = L('chile_caligus.json'); cv = CAL['versions'][-1]
    cal_at = sum(1 for e in CAL['entries'] if e.get('sp') == 'atlantic' and e.get('week') == CAL['entries'][-1].get('week'))
    v27 = OWN['c2027']
    summary = [
        f"Atlantic salmon only (coho and trout are kept apart: they do not sell in our markets). Harvest {Y}: about {OWN['e2026']:.0f} kt gutted ({sg(OWN['chg2026'], 1)}); projection {Y + 1}: {v27:.0f} kt ({sg(OWN['chg2027'], 1)}, range {sg(OWN['lo'])} to {sg(OWN['hi'])}). After +16 % in {Y - 1}, the harvest of the last three months ran {sg(OWN['last3'], 1)} on a year.",
        f"Now, from the wellboats ({MN[m - 1]} to the {P['to_day']}th, same days as {Y - 1}): {a_now} trips for Atlantic salmon against {a_ly} ({sg(pc(a_now, a_ly))}). Los Lagos {at['LL']['month']} against {at['LL']['month_ly']}, Aysén {at['AY']['month']} against {at['AY']['month_ly']}, Magallanes {at['MA']['month']} against {at['MA']['month_ly']} ({sg(pc(at['MA']['month'], at['MA']['month_ly']))}). The rise in total wellboat traffic is coho: {co['month']} trips against {co['month_ly']} ({sg(pc(co['month'], co['month_ly']))}).",
        f"Since January: {a_ytd} Atlantic trips against {a_ytd_ly} ({sg(pc(a_ytd, a_ytd_ly))}), while the official harvest to {OWN['ytd']['to']} is {sg(OWN['ytd']['chg'], 1)}: fewer but fuller trips, so trips give the direction of the month, not the tonnes.",
        f"Exports of Atlantic salmon in {MN[int(last_ex[5:]) - 1]}: {EX['atlantic'][last_ex] / 1000:.1f} kt against {EX['atlantic'][ly_ex] / 1000:.1f} kt ({sg(pc(EX['atlantic'][last_ex], EX['atlantic'][ly_ex]))})." + (f" Whole fish of 5 kg+: {b_now[0]:.1f} kt against {b_ly[0]:.1f} kt ({sg(pc(b_now[0], b_ly[0]))}); 6 kg+: {b_now[1]:.1f} kt against {b_ly[1]:.1f} kt ({sg(pc(b_now[1], b_ly[1]))})." if b_now and b_ly else ''),
        f"Fish in the sea (Aquabench, private benchmark quoted by brokers, to read as a direction only): biomass {fv['biomass_yoy_pct']:+.1f} % on a year in {MN[int(fk[5:]) - 1]}; feed fed {feed_txt}. Less feed and less biomass today mean less harvest in 6 to 12 months.",
    ]
    g = [{'label': 'Los Lagos', 'vals': [at['LL']['month_ly'], at['LL']['month']]}, {'label': 'Aysén', 'vals': [at['AY']['month_ly'], at['AY']['month']]},
         {'label': 'Magallanes', 'vals': [at['MA']['month_ly'], at['MA']['month']]}, {'label': 'Coho, Los Lagos', 'vals': [co['month_ly'], co['month']]}]
    g2 = [{'label': 'Atlantic', 'vals': [ll_a / 1000, ll_a / 1000 * ratio_a, ll_a / 1000 * pace3]}, {'label': 'Coho', 'vals': [ll_c / 1000, ll_c / 1000 * co['month'] / co['month_ly'], ll_c / 1000]}]
    last_year = [
        f"A year ago, {MN[m - 1]}–{MN[m % 12]} {Y - 1}: Los Lagos plants took in {ll_a / 1000:.0f} kt of Atlantic salmon and {ll_c / 1000:.0f} kt of coho (official). The whole of {Y - 1} ended +16 % for Atlantic salmon.",
        f"What happened then: the extra fish went out as big frozen and fresh whole fish. In December {Y - 1} Chile exported 9.7 kt of 6 kg+ (+43 %) at 6.00 $/kg (−23 %), while Norway raised its shipments to China by 46 %: big sizes were in surplus outside Europe and the 6–7 kg fell below the 4–5 kg in Europe.",
        f"Why it should be less this time: biomass is {fv['biomass_yoy_pct']:+.1f} % on a year, Atlantic trips are {sg(pc(a_now, a_ly))} this month and {sg(pc(a_ytd, a_ytd_ly))} since January, and the last three months of harvest ran {sg(OWN['last3'], 1)}.",
        "Why it could still weigh: the US tariff (12.5 % since July 2026) pushes Chilean fish towards Brazil and Asia, where it meets Norwegian big fish; and coho is abundant this season.",
    ]
    drivers = [
        ['down', 'Algae and El Niño, January to March', "The southern summer is the season of algal blooms; an El Niño year raises the risk of mass mortality. This is why the range is skewed down (−7 / +3 points)." + mur_txt()],
        ['down', 'Less biomass in the sea', f"Aquabench biomass {fv['biomass_yoy_pct']:+.1f} % on a year: fewer fish to harvest through the first half of {Y + 1}, unless they are harvested heavier."],
        ['either', 'Caligus and SRS', f"{cv['new']} farms added to Sernapesca's high-caligus list in the latest update ({cv['version'][:4]}-{cv['version'][4:6]}-{cv['version'][6:]}). Treatments slow growth; early harvests bring volume forward."],
        ['timing', 'US tariff', "12.5 % on Chilean salmon since 24 July 2026, exclusions under negotiation. A cut would pull fish back to the US and away from Brazil and Asia."],
        ['up', 'Heavier harvest weights', "With fewer fish, farmers can let them grow: more 5 kg+ and 6 kg+ per tonne harvested. Watch the size mix in customs data each month."],
        ['either', 'Coho season', f"Coho takes plant capacity from October to February ({100 * ll_c / (ll_a + ll_c):.0f} % of Los Lagos intake at this time last year). It does not compete with us, but it hides the Atlantic trend in total figures."],
    ]
    BR = barrios_cl()
    if BR:
        summary.append(BR[0]); drivers.insert(1, BR[1])
    # recolte nationale d'atlantique estimee par les bateaux (cl_harvest, build_chile_wellboats.py) : tuile, graphique
    HV = W.get('cl_harvest') or {}
    hv_tile, hv_chart = None, None
    if HV.get('estimate') and HV.get('official'):
        Ho, He, Fh = HV['official'], HV['estimate'], HV['fit']
        ke = max(He); kl = f"{int(ke[:4]) - 1}{ke[4:]}"
        ref = Ho.get(kl) or (HV.get('official_two_month_avg') or {}).get(kl)   # rapport manquant : moitie des deux mois
        hv_tile = [f"Atlantic harvest, {MN[int(ke[5:]) - 1]} {ke[:4]} (from the boats)", f"{He[ke]:.0f} kt",
                   (sg(pc(He[ke], ref)) + ' on a year' if ref else '') + f" · ±{100 * Fh['mape']:.0f} %"]
        ks = sorted(set(Ho) | set(He))[-9:]
        hv_chart = {'title': 'Atlantic salmon harvested in Chile each month, thousand tonnes', 'series': [['official (Subpesca)', '#c9d6cd'], ['estimated from the boats', '#0d5a44']],
                    'groups': [{'label': f"{MN[int(k[5:]) - 1]} {k[2:4]}", 'vals': [Ho.get(k), He.get(k) if k in He else next((x[1] for x in HV.get('test', []) if x[0] == k), None)]} for k in ks], 'dec': 0,
                    'note': f"Green bars on published months: the estimate made with earlier months only (blind test). Average error {100 * Fh['mape']:.0f} %, worst month {100 * Fh['worst']:.0f} % over {Fh['n_test']} months; "
                            f"repeating the previous month would be off by {100 * Fh['naive_mape']:.0f} %. Harvest per Atlantic trip: {list(HV['per_trip_t'].values())[-1]} t, against {list(HV['per_trip_t'].values())[0]} t early {min(HV['per_trip_t'])[:4]}: fewer but fuller trips."}
        summary.insert(1, f"From the boats: about {He[ke]:.0f} kt of Atlantic salmon harvested in {MN[int(ke[5:]) - 1]} {ke[:4]}"
                          + (f" ({sg(pc(He[ke], ref))} on a year)" if ref else '') + f", ahead of the official figure. Tested blind over {Fh['n_test']} months, this estimate was off by {100 * Fh['mape']:.0f} % on average (worst {100 * Fh['worst']:.0f} %).")
    return {'basin': 'cl', 'name': 'Chile', 'meta': {'updated': W['meta']['built'], 'data_to': f"wellboats to {W['meta']['last'][:10]}, customs to {ml(kc)}, official harvest to {OWN['ytd']['to']}", 'next': 'customs mid-month; Aquabench around the 25th'},
            'headline': {'label': f'Atlantic salmon harvest {Y + 1}, thousand tonnes gutted', 'value': v27, 'change': OWN['chg2027'], 'cur': OWN['e2026'], 'cur_label': f'{Y} estimate',
                         'range': [OWN['e2026'] * (1 + OWN['lo'] / 100), OWN['e2026'] * (1 + OWN['hi'] / 100)]},
            'tiles': ([hv_tile] if hv_tile else []) + [[f"Wellboat trips, Atlantic salmon, {MN[m - 1]} 1–{P['to_day']}", str(a_now), sg(pc(a_now, a_ly))],
                      [f"Wellboat trips, coho salmon, {MN[m - 1]} 1–{P['to_day']}", str(co['month']), sg(pc(co['month'], co['month_ly']))],
                      [f"Fish in the sea (Aquabench), {MN[int(fk[5:]) - 1]}", f"{fv['biomass_yoy_pct']:+.1f} %", 'on a year earlier'],
                      [f"Exports of 6 kg+ fish, {ml(kc)}", f"{b_now[1]:.1f} kt" if b_now else '—', sg(pc(b_now[1], b_ly[1])) if b_now and b_ly else '']],
            'summary': summary,
            'charts': ([hv_chart] if hv_chart else []) + [{'title': f"Wellboat trips, {MN[m - 1]} to the {P['to_day']}th, same days as {Y - 1}", 'series': [[str(Y - 1), '#c9d6cd'], [str(Y), '#0d5a44']], 'groups': g, 'dec': 0,
                        'note': 'Aysén and Magallanes farm Atlantic salmon almost only. Trips are attributed to a species by the farm visited.'},
                       {'title': f"Next two months · Los Lagos plant intake {MN[m - 1]}–{MN[m % 12]}, thousand tonnes", 'series': [['same period last year (official)', '#c9d6cd'], ['at this month\'s wellboat pace', '#0d5a44'], ['at the last three months\' harvest pace', '#e8a13a']], 'groups': g2,
                        'note': 'Official intake by species is published two months late; the green bar applies this month\'s change in trips to last year\'s tonnes.'}],
            'last_year': last_year, 'drivers': drivers, 'sections': BR[2] if BR else [],
            'links': [['Wellboats by farm and species', 'production.html#chile'], ['Exports by size and market', 'production.html#chile'], ['Caligus list', 'production.html#chile']],
            'method': 'Official Atlantic salmon harvest (Subpesca) to date, the rest carried at the pace of the last three months. Wellboat trips: Global Fishing Watch port visits, calibrated on the official national Atlantic harvest (Subpesca monthly reports; blind-test error about 5 % a month, worst month 13 %); Los Lagos plant intake (INE) kept as a check. Sizes: customs declarations, scaled up for the share without a declared size. Feed and biomass: Aquabench as quoted by brokers, not an official series.'}


def faroe_six(H, FA, intel):
    """Projection du 6 kg+ feroien par mois : chaque site grossit au rythme observe de son fermier (TGC des cycles termines,
    poids de smolt de Bakkafrost par trimestre), est abattu selon le temps en mer propre au fermier (Mowi comme Bakkafrost),
    et la part de 6 kg+ vient du poids moyen (loi log-normale, ecart 0,25, calee sur le tableau hebdomadaire par calibre)."""
    import math
    T = {int(k): v for k, v in FA['model']['temp'].items()}
    comp = {c['co']: c for c in H['comp']}
    # age moyen a l'abattage propre a chaque fermier : jours en mer ponderes par les poissons sortis, cycles termines sur 24 mois
    MID = {c: comp[c]['tgc']['days'] / 30.44 for c in comp}
    TAS = {c: round(MID[c] + 1.5) for c in comp}
    TGC = {c: comp[c]['tgc']['tgc'] for c in comp}
    SG = {q['q']: q['sg'] / 1000 for q in H['bk']['quarters'] if q.get('sg')}
    today = dt.date.today(); cur = today.year * 12 + today.month - 1
    ym = lambda i: f'{i // 12}-{i % 12 + 1:02d}'
    phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
    share6 = lambda m: phi((math.log(m / 6.0) + 0.25 ** 2 / 2) / 0.25) if m > 0 else 0
    def weight(co, start_i, at_i, tg):
        q = f'{start_i // 12}-Q{(start_i % 12) // 3 + 1}'
        w0 = SG.get(q, 0.45) if co == 'Bakkafrost' else 0.5
        dd = sum(T[i % 12 + 1] * 30.44 for i in range(start_i, at_i)) + T[at_i % 12 + 1] * 15
        return (((w0 * 1000) ** (1 / 3) + tg * dd / 1000) ** 3) / 1000 * 0.88       # kg vide
    # rythme observe : si une info de marche donne le poids d'un site, on cale la croissance du fermier dessus
    anchors = {}
    for e in intel:
        if e.get('site') and e.get('kg'):
            anchors[e['site']] = (e['kg'], dt.date.fromisoformat(e['date']))
    sites = [x for x in H['sites'] if x['fish'] > 0 and x.get('start')]
    adj = {}
    for x in sites:
        if x['site'] in anchors:
            kg, d = anchors[x['site']]; si = int(x['start'][:4]) * 12 + int(x['start'][5:]) - 1; ai = d.year * 12 + d.month - 1
            lo_, hi_ = 1.5, 5.0
            for _ in range(40):
                mid = (lo_ + hi_) / 2
                if weight(x['co'], si, ai, mid) < kg: lo_ = mid
                else: hi_ = mid
            adj[x['co']] = (lo_ + hi_) / 2
    for c, v in adj.items():
        TGC[c] = round(v, 2)
    # poissons deja abattus depuis le dernier comptage par site (tableau hebdomadaire) : retires des sites en cours d'abattage
    sd = dt.date.fromisoformat(H['meta']['stock_date']); Wk = {x['w']: x for x in H['weekly']}
    gone = sum((Wk[w].get(str(sd.year)) or {}).get('n', 0) for w in Wk if dt.date.fromisocalendar(sd.year, w, 4) > sd) * 1000
    inwin = [x for x in sites if int(x['start'][:4]) * 12 + int(x['start'][5:]) - 1 + TAS[x['co']] - 3 <= cur - 1]
    left = max(0.3, 1 - gone / max(1, sum(x['fish'] for x in inwin)))
    for x in inwin:
        x['fish'] = x['fish'] * left
    months = list(range(cur, cur + 7))
    out = {k: {ym(i): [0.0, 0.0] for i in months} for k in ('now', 'planned')}
    rows = []
    for x in sites:
        co = x['co']; si = int(x['start'][:4]) * 12 + int(x['start'][5:]) - 1
        end = si + TAS[co]; h0 = end - 3; mid = si + round(MID[co])
        forced = (x.get('lice') or 0) >= 2 and cur >= h0 - 1
        def spread(a, b):
            ms = [i for i in range(max(a, cur), b + 1)] or [cur, cur + 1]
            return ms
        ext = 2 if co != 'Hiddenfjord' else 0
        plan = spread(h0 + ext, end + ext) if not forced else [cur, cur + 1]; now = [cur, cur + 1] if forced else spread(h0, end)
        for key, ms in (('now', now), ('planned', plan)):
            for i in ms:
                if ym(i) in out[key]:
                    w = weight(co, si, i, TGC[co]); t = x['fish'] / len(ms) * w / 1e6
                    out[key][ym(i)][0] += t; out[key][ym(i)][1] += t * share6(w)
        wn = weight(co, si, cur, TGC[co]); we = weight(co, si, max(mid, cur), TGC[co])
        rows.append([x['name'].split(',')[0][:18], {'Bakkafrost': 'BF', 'Hiddenfjord': 'HF', 'Mowi': 'Mowi'}[co], str(cur - si), f'{wn:.1f}', f"{MN[max(h0, cur) % 12]}–{MN[(cur + 1 if forced else max(end, cur + 1)) % 12]}" + (' ⚠' if forced else ''),
                     f'{we:.1f}', f'{100 * share6(we):.0f} %', (h0, x)])
    rows.sort(key=lambda r: r[-1][0])
    forced_names = sorted({r[0] for r in rows if '⚠' in r[4]})
    return {'tot': {k: round(v[0], 1) for k, v in out['now'].items()}, 'months': [ym(i) for i in months], 'now': out['now'], 'planned': out['planned'], 'rows': [r[:-1] for r in rows], 'tgc': TGC, 'tas': TAS, 'mid': {c: round(v, 1) for c, v in MID.items()}, 'ncyc': {c: comp[c]['tgc']['n'] for c in comp}, 'forced': forced_names, 'adj': adj}


def faroe():
    H, OWN, FA = L('faroe_hfs.json'), L('own_supply.json')['basins']['FO'], L('faroe.json')
    Y, LW = H['meta']['LY'], H['meta']['LW']
    W = {x['w']: x for x in H['weekly']}
    wk = lambda y, a, b: [W[w][str(y)] for w in range(a, b + 1) if W.get(w) and W[w].get(str(y))]
    r4, r4l = wk(Y, LW - 3, LW), wk(Y - 1, LW - 3, LW)
    kt = lambda v: sum(x['kt'] for x in v); nn = lambda v: sum(x['n'] for x in v)
    wavg = lambda v: 1000 * kt(v) / nn(v)
    def sizes(v):
        z = [sum(x['sz'][i] for x in v) for i in range(9)]
        return [sum(z[:3]), z[3], z[4], z[5], sum(z[6:])]
    z_now, z_ly = sizes(r4), sizes(r4l)
    nxt = wk(Y - 1, LW + 1, min(52, LW + 9))                      # ce que l'an dernier a donne sur les ~2 mois suivants
    w8 = [w for w in range(LW - 7, LW + 1) if W.get(w) and W[w].get(str(Y)) and W[w].get(str(Y - 1))]
    six = lambda x: sum(x['sz'][5:])
    six_chart = {'title': f"6 kg+ harvested by week, tonnes gutted", 'series': [[str(Y - 1), '#c9d6cd'], [str(Y), '#0d5a44']], 'dec': 0,
                 'groups': [{'label': f'w{w}', 'vals': [six(W[w][str(Y - 1)]), six(W[w][str(Y)])]} for w in w8],
                 'note': 'All Faroese farmers, from the weekly harvest table by size.'}
    s6n, s6l = sum(six(W[w][str(Y)]) for w in w8[-4:]), sum(six(W[w][str(Y - 1)]) for w in w8[-4:])
    comp = {c['co']: c for c in H['comp']}; B = comp['Bakkafrost']
    sites = [x for x in H['sites'] if x['fish'] > 0]
    lim = (dt.date.today() + dt.timedelta(days=60)).strftime('%Y-%m')
    ready = [x for x in sites if x.get('hstart') and x['hstart'] <= lim]
    rb = lambda c: sum(x['fish'] for x in ready if x['co'] == c) / 1e6
    bkq = {q['q']: q for q in H['bk']['quarters']}
    fc = H['bk']['forecast']
    lice = [x for x in H['lice'] if x.get(str(Y)) and x[str(Y)]['n'] >= 10 and x.get(str(Y - 1))][-1]
    med = {m['k']: m for m in H['med']}
    mk = sorted(k for k in med if k // 100 == Y)[-3:]
    kd_now = sum(med[k]['kd'] for k in mk); kd_ly = sum(med[k - 100]['kd'] for k in mk if k - 100 in med)
    hot = sorted([x for x in sites if (x.get('kd_nomed') or 0) >= 2 or (x.get('lice') or 0) >= 1.5], key=lambda x: -(x.get('kd_nomed') or 0))
    stock = H['stock'][-1]; stock_ly = H['stock'][-13]
    q_last = sorted(bkq)[-1]; ql = bkq[q_last]; q_ly = bkq.get(f"{int(q_last[:4]) - 1}{q_last[4:]}", {})
    q4ly = bkq.get(f'{Y - 1}-Q4', {}); q1 = bkq.get(f'{Y}-Q1', {})
    summary = [
        f"Bakkafrost makes the Faroese market: {B['stock']:.1f} M fish in the sea out of {sum(v for k, v in stock.items() if k != 'k'):.1f} M, on {B['sites']} sites. Its fish count is flat on a year ({B['stock_ly']:.1f} M), and our reading of its smolt releases gives about {fc[-1]['mid']:.0f} kt over the four quarters to {fc[-1]['q']} (range {fc[-1]['lo']:.0f}–{fc[-1]['hi']:.0f}), against {fc[0]['mid']:.0f} kt to {fc[0]['q']}: a flat year after +12 % in {Y}.",
        f"Whole Faroes, last four weeks published (weeks {LW - 3}–{LW}): {kt(r4):.1f} kt gutted against {kt(r4l):.1f} kt a year earlier ({sg(pc(kt(r4), kt(r4l)))}), average weight {wavg(r4):.2f} kg against {wavg(r4l):.2f} kg. The fish are smaller: 6 kg+ are {100 * (z_now[3] + z_now[4]) / sum(z_now):.0f} % of the tonnes against {100 * (z_ly[3] + z_ly[4]) / sum(z_ly):.0f} %, and under 4 kg {100 * z_now[0] / sum(z_now):.0f} % against {100 * z_ly[0] / sum(z_ly):.0f} %.",
        f"Focus 6 kg+: {s6n / 1000:.1f} kt of 6 kg+ harvested in the last four weeks against {s6l / 1000:.1f} kt a year earlier ({sg(pc(s6n, s6l))}). Fish reach 6 kg after about 14 months at sea: today only Hov is there; Gøtuvík (12–13 months) is being emptied now, before it gets there.",
        f"Next two months: {len(ready)} sites are in or reaching their harvest window, holding {sum(x['fish'] for x in ready) / 1e6:.1f} M fish (Bakkafrost {rb('Bakkafrost'):.1f} M, Hiddenfjord {rb('Hiddenfjord'):.1f} M, Mowi {rb('Mowi'):.1f} M). Last year the following {len(nxt)} weeks gave {kt(nxt):.1f} kt from {nn(nxt) / 1000:.1f} M fish at {wavg(nxt):.2f} kg.",
        f"Lice are the pressure point: {lice[str(Y)]['m']:.2f} adult females per fish in week {lice['w']} against {lice[str(Y - 1)]['m']:.2f} a year earlier. Beyond declared treatments, sudden falls in lice counts with no medicine declared point to mechanical or freshwater treatments: {kd_now} in the last three months against {kd_ly} a year earlier; over two years {B['kd_nomed']} of Bakkafrost's {B['kd']} lice knock-downs had no medicine declared.",
        f"Bakkafrost harvest weight fell to {ql.get('w')} kg in {q_last} ({q_ly.get('w')} kg a year earlier) with {ql['h'] / 1000:.1f} kt harvested; its smolts go to sea at about {next((bkq[k]['sg'] for k in sorted(bkq, reverse=True) if bkq[k].get('sg')), 0):.0f} g.",
    ]
    last_year = [
        f"A year ago: Bakkafrost harvested {q4ly.get('h', 0) / 1000:.1f} kt in the fourth quarter of {Y - 1} at {q4ly.get('w')} kg, then {q1.get('h', 0) / 1000:.1f} kt in the first quarter of {Y} at {q1.get('w')} kg: a winter of big fish. In weeks {LW - 3}–{LW} of {Y - 1} the national average was {wavg(r4l):.2f} kg with {100 * (z_ly[3] + z_ly[4]) / sum(z_ly):.0f} % of 6 kg+.",
        f"Why this winter looks different: weights are lower now ({wavg(r4):.2f} kg), lice are higher ({lice[str(Y)]['m']:.2f} against {lice[str(Y - 1)]['m']:.2f}) and each treatment stops feeding for days. Sites with high lice in their harvest window are usually emptied rather than treated again, which brings smaller fish forward.",
        "Why it could still match last year: the number of fish is the same, sea temperature is close to normal, and Bakkafrost's growth per degree-day over finished cycles improved (" + f"{B['tgc']['tgc']:.2f} against {B['tgc_prev']['tgc']:.2f}).",
    ]
    drivers = [
        ['down', 'Lice and repeated treatments', f"{len([x for x in sites if (x.get('lice') or 0) >= 1])} sites with fish are at 1 adult female or more. Each mechanical or freshwater treatment costs days of growth and some fish; the sites concerned are listed below."],
        ['timing', 'Sites emptied early', "Sites in their harvest window with high lice (" + ', '.join(f"{x['name']} {x['lice']:.1f}" for x in ready if (x.get('lice') or 0) >= 1.5) + ") are likely to be harvested out fast: more volume now, smaller sizes, less in February–March."],
        ['up', 'Bigger smolts', "Bakkafrost releases smolts of 400 g and more: shorter time at sea and a steadier flow. If the yield per smolt improves, the top of the range applies."],
        ['either', 'Monthly Bakkafrost update', "Bakkafrost publishes its harvest, smolt releases and sites each month and quarter: the next one tells whether weights recover."],
        ['down', 'Winter weather', "Storms delay harvests and treatments from December to February; delayed treatments let lice build up."],
    ]
    intel = L('faroe_intel.json')['entries'] if os.path.exists(os.path.join(D, 'faroe_intel.json')) else []
    WB = L('faroe_wellboats.json') if os.path.exists(os.path.join(D, 'faroe_wellboats.json')) else None
    secs_wb = []
    if WB:
        wks = sorted(WB['weekly'])[-8:]
        secs_wb = [{'title': 'Wellboat deliveries to the harvest stations, by week', 'cols': ['Week', 'Glyvrar plant', 'Vágur plant', 'loaded at Gøtuvík'],
                    'rows': [[k, str(WB['weekly'][k].get('Glyvrar plant', 0)), str(WB['weekly'][k].get('Vágur plant (Suðuroy)', 0)), str((WB.get('loadings') or {}).get(k, {}).get('Gøtuvík', 0))] for k in reversed(wks)],
                    'note': f"Calls of two hours or more by the wellboats Hans á Bakka (Bakkafrost) and Vesthav at a harvest station, from ship positions (Global Fishing Watch), to {WB['meta']['last'][:10]}; positions arrive a few days late, so the latest week is incomplete."}]
        lastw = wks[-2] if len(wks) > 1 else wks[-1]
        summary.append(f"Boats: {WB['weekly'][lastw].get('Glyvrar plant', 0)} wellboat deliveries to Bakkafrost's Glyvrar plant in week {lastw[-2:]}, {WB['weekly'][wks[-1]].get('Glyvrar plant', 0)} so far in week {wks[-1][-2:]} (positions to {WB['meta']['last'][:10]}).")
    for e in intel:
        e.setdefault('site', (e.get('sites') or [None])[0])
    SX = faroe_six(H, FA, intel)
    mly = collections.defaultdict(float)
    for w_, x in W.items():
        for yy in (Y - 1, Y):
            if x.get(str(yy)):
                d_ = dt.date.fromisocalendar(yy, w_, 4); mly[f'{yy}-{d_.month:02d}'] += sum(x[str(yy)]['sz'][5:]) / 1000
    lyk = lambda k: f"{int(k[:4]) - 1}{k[4:]}"
    gs = [{'label': MN[int(k[5:]) - 1], 'vals': [mly.get(lyk(k), 0), SX['now'][k][1], SX['planned'][k][1]]} for k in SX['months']]
    six_proj = {'title': '6 kg+ by month, thousand tonnes gutted · projection', 'series': [['a year earlier (actual)', '#c9d6cd'], ['projected at today\'s time at sea', '#0d5a44'], ['if fish stayed two months longer, as before', '#e8a13a']], 'dec': 1, 'groups': gs,
                'note': f"Each farm grows at its farmer's observed pace (growth per degree-day: Bakkafrost {SX['tgc']['Bakkafrost']:.2f}" + (', set on the 6.2 kg reported at Hov' if 'Bakkafrost' in SX['adj'] else '') + f", Hiddenfjord {SX['tgc']['Hiddenfjord']:.2f}, Mowi {SX['tgc']['Mowi']:.2f}) and is harvested around the farmer's own average age at harvest over its finished cycles: {SX['mid']['Bakkafrost']:.0f} months for Bakkafrost ({SX['ncyc']['Bakkafrost']} cycles), {SX['mid']['Hiddenfjord']:.0f} for Hiddenfjord ({SX['ncyc']['Hiddenfjord']}), {SX['mid']['Mowi']:.0f} for Mowi ({SX['ncyc']['Mowi']} cycles only). Hiddenfjord and Mowi do not publish their harvest weights: their growth is estimated from the national average weight in the months their farms were emptied, so their figures are the weakest. The share of 6 kg+ follows from the average weight. A first version: read the shape more than the level."}
    low = min(SX['months'][1:], key=lambda k: SX['now'][k][1] / max(0.1, mly.get(lyk(k), 0.1)))
    lost = sum(SX['planned'][k][1] - SX['now'][k][1] for k in SX['months'][1:5])
    tot_n = sum(SX['now'][k][1] for k in SX['months'][1:5]); tot_l = sum(mly.get(lyk(k), 0) for k in SX['months'][1:5])
    summary.insert(2, f"The 6 kg+ gap ahead: over {MN[int(SX['months'][1][5:]) - 1]}–{MN[int(SX['months'][4][5:]) - 1]} we project about {tot_n:.1f} kt of 6 kg+ against {tot_l:.1f} kt a year earlier ({sg(pc(tot_n, tot_l))}). The lowest month is {MN[int(low[5:]) - 1]}: {SX['now'][low][1]:.1f} kt against {mly.get(lyk(low), 0):.1f} kt. "
                      + f"Why: the farms due then were stocked in February–April {Y} and reach only about 5 kg at {SX['mid']['Bakkafrost']:.0f} months, Bakkafrost's average age at harvest over its recent cycles (cycles ended at {round(comp['Bakkafrost']['tas'])} months, against {round(comp['Bakkafrost']['tas_prev'])} before). Two more months at sea would give {sum(SX['planned'][k][1] for k in SX['months'][1:5]):.1f} kt of 6 kg+ over the same months, but later."
                      + (f" {' and '.join(SX['forced'])} are emptied now at about 13 months because of lice: only about a month ahead of Bakkafrost's usual time, so the effect on 6 kg+ is small; the gap comes from the shorter cycles." if SX['forced'] else ''))
    st_rows = [[x['name'].split(',')[0][:20], {'Bakkafrost': 'BF', 'Hiddenfjord': 'HF', 'Mowi': 'Mowi'}[x['co']], f"{x['fish'] / 1e6:.2f}", (MN[int(x['hstart'][5:]) - 1] + ' ' + x['hstart'][2:4]) if x.get('hstart') else '', f"{x['lice']:.2f}" if x.get('lice') is not None else '—', str(x.get('trt') or 0), str(x.get('kd_nomed') or 0)]
               for x in sorted(sites, key=lambda x: (x.get('hstart') or '9'))]
    return {'basin': 'fo', 'name': 'Faroe Islands', 'meta': {'updated': dt.date.today().isoformat(), 'data_to': f"weekly harvest by size to week {LW}, fish per site to {H['meta']['stock_date']}, lice to {H['meta']['lice_last']} (all public, Faroese food and veterinary authority; Bakkafrost reports)", 'next': 'weekly harvest table; Bakkafrost monthly update'},
            'headline': {'label': f'Harvest {Y + 1}, thousand tonnes gutted', 'value': OWN['c2027'], 'change': OWN['chg2027'], 'cur': OWN['e2026'], 'cur_label': f'{Y} estimate', 'range': [OWN['c2027'] * 0.95, OWN['c2027'] * 1.05]},
            'tiles': [['Average weight, 4 weeks', f"{wavg(r4):.2f} kg", f"{wavg(r4l):.2f} kg a year ago"], ['6 kg+ share', f"{100 * (z_now[3] + z_now[4]) / sum(z_now):.0f} %", f"{100 * (z_ly[3] + z_ly[4]) / sum(z_ly):.0f} % a year ago"],
                      ['Lice, adult females', f"{lice[str(Y)]['m']:.2f}", f"{lice[str(Y - 1)]['m']:.2f} a year ago"], ['Bakkafrost fish in the sea', f"{B['stock']:.1f} M", f"{B['stock_ly']:.1f} M a year ago"]],
            'summary': summary,
            'charts': [six_proj, six_chart, {'title': f"Harvest by size, weeks {LW - 3}–{LW}, tonnes gutted", 'series': [[str(Y - 1), '#c9d6cd'], [str(Y), '#0d5a44']], 'dec': 0,
                        'groups': [{'label': l, 'vals': [a, b]} for l, a, b in zip(['under 4 kg', '4–5', '5–6', '6–7', '7 kg+'], z_ly, z_now)]},
                       {'title': 'Fish in the sea by farmer, million', 'series': [['a year ago', '#c9d6cd'], ['now', '#0d5a44']], 'dec': 1,
                        'groups': [{'label': c, 'vals': [stock_ly[c], stock[c]]} for c in ('Bakkafrost', 'Hiddenfjord', 'Mowi')]}],
            'last_year': last_year, 'drivers': drivers, 'intel': intel,
            'sections': [{'title': 'When each farm reaches 6 kg · growth at the observed pace', 'cols': ['Site', '', 'months at sea', 'kg now', 'harvest', 'kg mid-harvest', '6 kg+ then'], 'rows': SX['rows'], 'note': 'Gutted weight, estimated. ⚠ = high lice in or near the harvest window: counted as emptied within two months.'}] + secs_wb + [{'title': 'Sites with fish · harvest window, lice, treatments in the current cycle', 'cols': ['Site', '', 'fish M', 'harvest', 'lice', 'decl.', 'inf.'], 'note': 'decl. = treatments declared in the current cycle; inf. = treatments inferred from sharp falls in lice with no medicine declared.', 'rows': st_rows}],
            'links': [['Bakkafrost monthly farm data', 'https://www.bakkafrost.com/en/sustainability/data'], ['Faroe Islands tab', 'production.html#faroe']],
            'method': 'Public data only. Fish per site, lice counts, declared treatments and the weekly harvest by size come from the Faroese food and veterinary authority; Bakkafrost figures from its monthly and quarterly reports. Inferred treatment = a sharp fall in a site\'s lice count between two counts with no medicine declared. Harvest window = usual time at sea of the farmer from the month the site was stocked. No site-by-site tonnage projection: tested over 18 months it was 30 % off at one month.'}


def canada():
    T, X, BC, AT, C, OWN, US = L('canada_trade.json'), L('canada_extra.json'), L('canada_bc.json'), L('canada_atl.json'), L('canada.json'), L('own_supply.json')['basins']['CA'], L('us_imports.json')
    last = T['meta']['last']; Y = last // 100
    P = collections.defaultdict(float)
    for r in T['rows']:
        if r[2] == 0:
            P[(r[0], r[1])] += r[5] / 1000
    prev = lambda k, n: (k // 100 * 12 + k % 100 - 1 - n) // 12 * 100 + (k // 100 * 12 + k % 100 - 1 - n) % 12 + 1
    m3 = [prev(last, 2), prev(last, 1), last]
    pv = lambda p, ks: sum(P.get((k, p), 0) for k in ks)
    provs = [('BC', 'British Columbia'), ('NB', 'New Brunswick'), ('NL', 'Newfoundland'), ('NS', 'Nova Scotia')]
    g1 = [{'label': n, 'vals': [pv(p, [k - 100 for k in m3]), pv(p, m3)]} for p, n in provs]
    tot3, tot3l = sum(x['vals'][1] for x in g1), sum(x['vals'][0] for x in g1)
    ytd = [k for k in range(Y * 100 + 1, last + 1)]
    # Etats-Unis : entier frais canadien, volume et prix a la frontiere
    U = collections.defaultdict(lambda: [0.0, 0.0]); UN = collections.defaultdict(lambda: [0.0, 0.0])
    for ym, o, f, t, usd, *_ in US['rows']:
        if f == 0 and o == 'CA':
            U[ym][0] += t; U[ym][1] += usd
        if f == 0 and o == 'NO':
            UN[ym][0] += t; UN[ym][1] += usd
    ul = max(U); um = [prev(ul, 1), ul]
    ut = lambda ks: sum(U[k][0] for k in ks) / 1000; up = lambda ks: sum(U[k][1] for k in ks) / sum(U[k][0] for k in ks)
    unp = lambda ks: sum(UN[k][1] for k in ks) / max(1, sum(UN[k][0] for k in ks))
    # Colombie-Britannique : projection par trimestre du modele par ferme, contre le meme trimestre un an plus tot (exports observes)
    O = X['outlook']; obs = O['observed']
    qs = [q for q in O['current']['quarters'] if q['q'] > f"{Y}Q{(last % 100 - 1) // 3 + 1}"][:4]
    g2 = [{'label': q['q'][4:] + ' ' + q['q'][:4], 'vals': [obs.get(f"{int(q['q'][:4]) - 1}{q['q'][4:]}", q['t']) / 1000 if obs.get(f"{int(q['q'][:4]) - 1}{q['q'][4:]}") else 0, q['t'] / 1000]} for q in qs]
    # le trimestre un an plus tot peut lui-meme etre une projection : le signaler
    for g, q in zip(g2, qs):
        k = f"{int(q['q'][:4]) - 1}{q['q'][4:]}"
        if k not in obs:
            pq = next((x for x in O['current']['quarters'] if x['q'] == k), None); g['vals'][0] = pq['t'] / 1000 if pq else 0; g['label'] += '*'
    mo = BC['months'][-1]; mo_ly = next((x for x in BC['months'] if x['k'] == mo['k'] - 100), None)
    now = BC['now']; harv = [n for n in now if n['st'] == 'harvesting']
    bad = sorted([n for n in now if n['loss'] >= 20], key=lambda n: -n['loss'])
    lice = C['lice'][-1]
    isa = [x for x in AT['isa'] if x['year'] == Y and x['prov'] == 'New Brunswick']; isa_ly = [x for x in AT['isa'] if x['year'] == Y - 1 and x['prov'] == 'New Brunswick']
    mit = {m['y']: m for m in BC['mitigation']}
    ssn = BC['stocked_same_month'][-1]; ssl = BC['stocked_same_month'][-2]
    mname = lambda k: MN[k % 100 - 1]
    summary = [
        f"Canada matters for the US market first. Latest three months of fresh whole exports ({mname(m3[0])}–{mname(m3[2])} {Y}): {tot3:.1f} kt against {tot3l:.1f} kt a year earlier ({sg(pc(tot3, tot3l))}). British Columbia {g1[0]['vals'][1]:.1f} kt ({sg(pc(g1[0]['vals'][1], g1[0]['vals'][0]))}), New Brunswick {g1[1]['vals'][1]:.1f} kt ({sg(pc(g1[1]['vals'][1], g1[1]['vals'][0]))}).",
        f"The year turned in August. British Columbia shipped {pv('BC', [Y * 100 + m for m in range(2, 8)]):.0f} kt from February to July against {pv('BC', [(Y - 1) * 100 + m for m in range(2, 8)]):.0f} kt a year earlier, then {P.get((last, 'BC'), 0):.1f} kt in {mname(last)} against {P.get((last - 100, 'BC'), 0):.1f} kt: the farms were emptied early in the year and little is left for the autumn.",
        f"Seen from the US border ({mname(um[0])}–{mname(um[1])}): {ut(um):.1f} kt of Canadian fresh whole salmon against {ut([k - 100 for k in um]):.1f} kt a year earlier ({sg(pc(ut(um), ut([k - 100 for k in um])))}), at {up(um):.2f} $/kg against {up([k - 100 for k in um]):.2f} $/kg ({sg(pc(up(um), up([k - 100 for k in um])))}). Norwegian whole fish entered at {unp(um):.2f} $/kg over the same months.",
        f"British Columbia, next quarters (our farm-by-farm model): " + ', '.join(f"{g['label'].replace('*', '')} {g['vals'][1]:.1f} kt ({sg(pc(g['vals'][1], g['vals'][0]))})" for g in g2 if g['vals'][0]) + ". Low until spring, then a recovery that depends on fish not yet big enough to count on.",
        f"On the farms (federal fisheries data, to {mname(mo['k'])} {mo['k'] // 100}, five months late): {ssn['sites']} farms stocked against {ssl['sites']} a year earlier; mortality {mo['mort']:.1f} % of fish in the month" + (f" against {mo_ly['mort']:.1f} % a year earlier" if mo_ly else '') + f"; {len(harv)} farms harvesting, {len(bad)} with more than 20 % lost since stocking.",
        f"East coast: {len(isa)} detections of infectious salmon anaemia in New Brunswick in {Y} ({len(isa_ly)} in {Y - 1}); New Brunswick exports are down {abs(pc(pv('NB', ytd), pv('NB', [k - 100 for k in ytd]))):.0f} % since January. Newfoundland harvests from December to May: {pv('NL', [Y * 100 + m for m in range(1, 6)]):.1f} kt in January–May {Y} against {pv('NL', [(Y - 1) * 100 + m for m in range(1, 6)]):.1f} kt.",
    ]
    summary.append("How much is Newfoundland: the province reported 30.6 kt of Atlantic salmon produced in 2025 (15.6 kt in 2023), about 29 % of Canadian salmon once added to Statistics Canada's figure for the other provinces (73.7 kt). But only about 10 % of Canadian exports are recorded as coming from Newfoundland: much of its fish is processed in or shipped through New Brunswick and counted there. Read New Brunswick and Newfoundland exports together as the east coast. The industry's own report puts all Canadian farmed salmon at just over 109 kt in 2024, against 148 kt in 2016.")
    summary.append("Ownership: Mowi agreed in June 2026 to sell its Canada East business (about 9 kt a year, Newfoundland and New Brunswick) to Cooke. After the sale Cooke holds most of the east coast and publishes no volumes: the east coast becomes harder to read, not easier.")
    nl_ly = pv('NL', [(Y - 1) * 100 + 11, (Y - 1) * 100 + 12, Y * 100 + 1]); bc_ly = pv('BC', [(Y - 1) * 100 + 10, (Y - 1) * 100 + 11, (Y - 1) * 100 + 12])
    last_year = [
        f"A year ago, October–December {Y - 1}: British Columbia exported {bc_ly:.1f} kt of fresh whole salmon (only {P.get(((Y - 1) * 100 + 12, 'BC'), 0):.1f} kt in December) and Newfoundland started its season in November ({nl_ly:.1f} kt from November to January). Canadian fish entered the US at {up([(Y - 1) * 100 + 10, (Y - 1) * 100 + 11, (Y - 1) * 100 + 12]):.2f} $/kg.",
        f"What happened then: British Columbia came back strongly from February {Y}, harvesting early and heavily until July, which pushed Canadian volume to the US up by more than half in the spring.",
        f"Why this winter should be thinner: British Columbia has fewer farms stocked ({ssn['sites']} against {ssl['sites']}), higher mortality, and our model gives {g2[0]['vals'][1]:.1f} kt for {g2[0]['label'].replace('*', '')} and {g2[1]['vals'][1]:.1f} kt for {g2[1]['label'].replace('*', '')}. New Brunswick is held back by the disease. Newfoundland is the unknown: its winter harvest decides whether the US east coast is short of Canadian fish from December to March.",
    ]
    drivers = [
        ['down', 'British Columbia mortality', f"{mo['mort']:.1f} % in {mname(mo['k'])}, rising for four months; Cermaq's former Grieg farms at {mo['co'].get('Grieg (now Cermaq)', 0):.1f} %. Farms with heavy losses: " + ', '.join(f"{n['name']} ({n['loss']:.0f} %)" for n in bad[:4]) + '.'],
        ['down', 'Sea lice in British Columbia', f"{lice['over']} of {lice['sites']} farms above the threshold of {lice['thr']} in {mname(lice['m'])}. Above it, farms must treat or harvest before the wild salmon migration (March–June): early harvests of small fish."],
        ['down', 'Infectious salmon anaemia in New Brunswick', f"{len(isa)} detections in {Y}, the latest on {isa[0]['date']}. Affected farms are emptied early."],
        ['either', 'Newfoundland winter', "Harvest runs December to May. Very cold water (superchill) in February–March has caused mass mortality before; a normal winter brings 1 to 1.7 kt a month to the US east coast."],
        ['down', 'Farm licences in British Columbia', "The federal government plans to end open-net farming in British Columbia by mid-2029: companies stock fewer farms each year, and the fall in farms stocked is the long trend behind the numbers."],
        ['timing', 'Early harvests', f"As in {Y}, heavy harvests in spring leave little for autumn. If the same happens in {Y + 1}, volume to the US peaks in March–June and falls from August."],
    ]
    rows = [[n['name'], n['co'].replace('Cermaq (ex-Grieg)', 'Cermaq*'), n['st'].replace('grow-out', 'growing').replace('smolt entry', 'smolts'), str(n['mo']), f"{n['loss']:.0f} %", f"{n['mtb'] / 1000:.1f}"] for n in sorted(now, key=lambda n: -n['mo'])]
    trt = [[str(y), str(m['feed']), str(m['bath']), str(m['mech']), str(m['nonmed']), str(m['harvest'])] for y, m in sorted(mit.items())]
    wb_sec = []
    if os.path.exists(os.path.join(D, 'canada_wellboats.json')):
        WBC = L('canada_wellboats.json'); mm = collections.defaultdict(lambda: [0, 0, 0])
        for k, v in WBC['weekly'].items():
            mth = dt.date.fromisocalendar(int(k[:4]), int(k[6:]), 4).strftime('%Y-%m')
            mm[mth][0] += v.get('NB|BLACKS HARBOUR', 0); mm[mth][1] += sum(n for st_, n in v.items() if st_.startswith('BC|')); mm[mth][2] += sum(n for st_, n in v.items() if st_.startswith('NL|'))
        ks = sorted(mm)[-13:]
        wb_sec = [{'title': 'Wellboat calls by month · first signal before trade data', 'cols': ['Month', 'Blacks Harbour (N.B.)', 'British Columbia', 'Newfoundland'],
                   'rows': [[f"{MN[int(k[5:]) - 1]} {k[:4]}", str(mm[k][0]), str(mm[k][1]), str(mm[k][2])] for k in reversed(ks)],
                   'note': f"Stops of an hour or more by the wellboats at the Cooke plant of Blacks Harbour and at British Columbia harvest stations (Global Fishing Watch, to {WBC['meta']['last'][:10]}; the latest month is incomplete). Not yet calibrated against tonnes: read the direction. Newfoundland: only calls at Cashel Cove are detected, during the harvest season (December–May); the rest of the south coast is not covered."}]
    e26 = OWN['e2026']; v27 = OWN['c2027']
    return {'basin': 'ca', 'name': 'Canada', 'meta': {'updated': dt.date.today().isoformat(), 'data_to': f"exports by province to {mname(last)} {Y} (Statistics Canada), US imports to {mname(ul)} (US Census), British Columbia farms to {mname(mo['k'])} (federal fisheries department)", 'next': 'October trade data, early December'},
            'headline': {'label': f'Harvest {Y + 1}, thousand tonnes gutted', 'value': v27, 'change': OWN['chg2027'], 'cur': e26, 'cur_label': f'{Y} estimate', 'range': [e26 * (1 + OWN['lo'] / 100), e26 * (1 + OWN['hi'] / 100)]},
            'tiles': [[f'Exports, {mname(m3[0])}–{mname(m3[2])}', f'{tot3:.1f} kt', sg(pc(tot3, tot3l))], [f'To the US, {mname(um[0])}–{mname(um[1])}', f'{ut(um):.1f} kt', sg(pc(ut(um), ut([k - 100 for k in um])))],
                      ['Price at the US border', f'{up(um):.2f} $/kg', sg(pc(up(um), up([k - 100 for k in um])))], ['BC farms stocked', str(ssn['sites']), f"{ssl['sites']} a year ago"]],
            'summary': summary,
            'charts': [{'title': f"Fresh whole exports by province, {mname(m3[0])}–{mname(m3[2])}, thousand tonnes", 'series': [[str(Y - 1), '#c9d6cd'], [str(Y), '#0d5a44']], 'groups': g1, 'dec': 1},
                       {'title': 'British Columbia, harvest by quarter, thousand tonnes', 'series': [['same quarter a year earlier', '#c9d6cd'], ['projected from the farms', '#0d5a44']], 'groups': g2, 'dec': 1,
                        'note': 'Projection: farms in the sea by age × the usual tonnes per farm and month of harvest. * = the year-earlier quarter is itself a projection. Tested on past quarters, the model is right on direction and about 20–30 % off on a single quarter.'}],
            'last_year': last_year, 'drivers': drivers,
            'sections': wb_sec + ([{'title': 'Newfoundland · plants licensed for farmed salmon', 'cols': ['Company', 'Town', 'Licence'], 'rows': L('canada_plants_nl.json')['plants'],
                                    'note': 'Provincial list of licensed processors, 2026-27. Harbour Breton, Hermitage and St. Alban\'s are the south-coast harvest plants; no wellboat calls are detected at these three ports, so their activity cannot be followed from ship positions.'}] if os.path.exists(os.path.join(D, 'canada_plants_nl.json')) else []) + [{'title': 'British Columbia · farms with fish', 'cols': ['Farm', '', 'state', 'months', 'lost', 'licence kt'], 'rows': rows, 'note': 'Cermaq* = former Grieg Seafood BC farms. Lost = share of fish lost since stocking. No fish numbers are published per farm.'},
                         {'title': 'British Columbia · sea-lice treatments by year', 'cols': ['Year', 'in feed', 'bath', 'mechanical', 'other non-medicinal', 'harvest'], 'rows': trt, 'note': f"Events declared to the federal fisheries department; {max(mit)} to {BC['meta']['mit_last']}."}],
            'links': [['Canada tab', 'production.html#canada']],
            'method': 'Level: Statistics Canada production, carried forward by exports. Short term: exports by province of origin (Statistics Canada) and US imports at the border (US Census), both about five weeks after the month. British Columbia farms: licences, monthly mortality, lice and treatments by farm from the federal fisheries department, five months late. East coast: provincial registers and disease notices; no monthly harvest or mortality by farm is published there, so exports are the only monthly measure.'}


def gb_harvest_model():
    """Ecosse : recolte par trimestre vue des registres et des wellboats (data/scotland_harvest_model.json), fermiers fiables seulement."""
    try:
        M = L('scotland_harvest_model.json')
    except Exception as e:  # noqa: BLE001
        print('ATTENTION modele de recolte Ecosse illisible :', repr(e)[:100]); return []
    F = {c: r for c, r in M['farmers'].items() if r.get('reliable')}
    if not F:
        return []
    sh = {'Scottish Sea Farms': 'SSF'}; cur = M['meta']['current_quarter']
    qs = sorted({q[0] for r in F.values() for q in r['quarters']})[-6:]
    f1 = lambda v: '' if v is None else f'{v:.1f}'
    rows = []
    for q in qs:
        row = [q.replace('-', ' ') + (' (so far)' if q == cur else '')]
        for c, r in F.items():
            d = {x[0]: x for x in r['quarters']}.get(q, [q, None, None]); row += [f1(d[1]), f1(d[2])]
        rows.append(row)
    cols = ['Quarter'] + [x for c in F for x in (f'{sh.get(c, c)} est.', f'{sh.get(c, c)} reported')]
    err = ', '.join(f"{sh.get(c, c)} {r['mean_error_pct']} %" for c, r in F.items())
    out = [{'title': 'Harvest seen from farm registers and wellboats, thousand tonnes gutted', 'cols': cols, 'rows': rows,
            'note': f"Average error in a blind test against the harvest each farmer published: {err}. {M['meta']['limits']} {M['meta']['method']}"}]
    now = [[c and sh.get(c, c), x[0], str(x[1]), f"{x[2] / 1000:.1f}"] for c, r in F.items() for x in r['in_harvest_now'][:6]]
    if now:
        out.append({'title': 'Farms being harvested now (wellboat trips to a plant, last five weeks)', 'cols': ['Farmer', 'Farm', 'trips', 'licence kt'],
                    'rows': now, 'note': f"Wellboat positions to {M['meta']['trips_to']}; lice reports to {M['meta']['lice_last_week']}."})
    return out


def scotland():
    S = L('scotland_outlook.json'); F = S['farmers']; Y = S['meta']['year']; y0, y1 = str(Y), str(Y + 1)
    t0 = sum(f['rows'][y0]['t_est'] for f in F.values()) / 1000; t1 = sum(f['rows'][y1]['t_est'] for f in F.values()) / 1000
    lo = sum(f['rows'][y1]['lo'] for f in F.values()) / 1000; hi = sum(f['rows'][y1]['hi'] for f in F.values()) / 1000
    sh = {'Scottish Sea Farms': 'SSF', 'Bakkafrost Scotland': 'Bakkafrost'}
    g = [{'label': sh.get(c, c), 'vals': [f['next2']['t_ly_actual'] / 1000, f['next2']['t_pace'] / 1000, f['next2']['t_like_ly'] / 1000]} for c, f in F.items()]
    tp = sum(x['vals'][1] for x in g); tl = sum(x['vals'][2] for x in g); ta = sum(x['vals'][0] for x in g)
    nq = sum(f['next_q']['t'] for f in F.values()) / 1000; nql = sum(f['next_q']['ly_t'] for f in F.values()) / 1000
    mm = S['meta']['mortality_month']
    return {'basin': 'gb', 'name': 'Scotland', 'page': 'scotland-outlook.html', 'meta': {'updated': S['meta']['built'], 'data_to': f"mortality to {MN[int(mm[5:]) - 1]} {mm[:4]}, lice reports to {S['meta']['lice_last_week']}", 'next': 'November mortality report'},
            'headline': {'label': f'Five main farmers, harvest {y1}, thousand tonnes gutted', 'value': t1, 'change': pc(t1, t0), 'cur': t0, 'cur_label': f'{y0} estimate', 'range': [lo, hi]},
            'tiles': [['Next two months', f'{tp:.0f} kt', f'{tl:.0f} kt if like last year'], [f"Q{list(F.values())[0]['next_q']['q'][-1]} {list(F.values())[0]['next_q']['q'][:4]}", f'{nq:.0f} kt', sg(pc(nq, nql))]],
            'summary': S['summary'][:6],
            'charts': [{'title': 'Next two months, thousand tonnes gutted', 'series': [['same two months last year', '#c9d6cd'], ['ready farms at the usual pace', '#0d5a44'], ["if mortality and early harvests repeat last year's", '#e8a13a']], 'groups': g}],
            'last_year': [], 'drivers': S['drivers'], 'sections': gb_harvest_model(),
            'links': [['Full outlook by farmer', 'scotland-outlook.html'], ['Mortality by farm', 'scotland-mortality.html'], ['Stocking and cycles', 'scotland-cycles.html']], 'method': S['meta']['method'],
            '_two': [ta, tp, tl]}


def main():
    no, cl, gb, fo, ca = norway(), chile(), scotland(), faroe(), canada()
    OWN = L('own_supply.json')['basins']
    Y = dt.date.today().year
    rows = [['Norway', no['headline']['cur'], no['headline']['value'], 'outlook.html?b=no'], ['Chile (Atlantic)', cl['headline']['cur'], cl['headline']['value'], 'outlook.html?b=cl'],
            ['Scotland', gb['headline']['cur'], gb['headline']['value'], 'scotland-outlook.html'],
            ['Faroe Islands', OWN['FO']['e2026'], OWN['FO']['c2027'], 'outlook.html?b=fo'], ['Canada', OWN['CA']['e2026'], OWN['CA']['c2027'], 'outlook.html?b=ca'],
            ['Tasmania', OWN['AU']['e2026'], OWN['AU']['c2027'], 'production.html#australia'], ['Iceland', OWN['IS']['e2026'], OWN['IS']['c2027'], 'production.html#iceland']]
    t0, t1 = sum(r[1] for r in rows), sum(r[2] for r in rows)
    nq = no['charts'][1]['groups']
    summary = [
        f"World farmed Atlantic salmon, seven basins: about {t1:.0f} kt gutted in {Y + 1} against {t0:.0f} kt in {Y} ({sg(pc(t1, t0), 1)}). Norway {sg(no['headline']['change'], 1)}, Chile {sg(cl['headline']['change'], 1)}, Scotland {sg(gb['headline']['change'])}, Faroe Islands {sg(pc(OWN['FO']['c2027'], OWN['FO']['e2026']))}, Iceland {sg(pc(OWN['IS']['c2027'], OWN['IS']['e2026']))}.",
        f"Flat volume, different fish. Norway makes the market and its fish are bigger: 5 kg+ {sg(pc(nq[1]['vals'][1], nq[1]['vals'][0]))} and 6 kg+ {sg(pc(nq[2]['vals'][1], nq[2]['vals'][0]))} in the first quarter of {Y + 1} if this year's exceptional biology holds, still {sg(pc(nq[1]['vals'][2], nq[1]['vals'][0]))} and {sg(pc(nq[2]['vals'][2], nq[2]['vals'][0]))} if growth falls back to normal.",
        no['summary'][1],
        f"Chile: {cl['summary'][1]}",
        f"Scotland: {gb['summary'][0]}",
        f"Scotland, next two months: about {gb['_two'][1]:.0f} kt at the usual pace, {gb['_two'][2]:.0f} kt if mortality and early harvests repeat last year's ({gb['_two'][0]:.0f} kt a year ago).",
    ]
    drivers = [['Norway'] + no['drivers'][0], ['Norway'] + no['drivers'][2], ['Chile'] + cl['drivers'][0], ['Chile'] + cl['drivers'][3], ['Scotland'] + gb['drivers'][0], ['Scotland'] + gb['drivers'][1]]
    glob = {'basin': 'global', 'name': 'All basins', 'meta': {'updated': dt.date.today().isoformat(), 'data_to': 'latest of each basin', 'next': ''},
            'headline': {'label': f'Atlantic salmon harvest {Y + 1}, seven basins, thousand tonnes gutted', 'value': t1, 'change': pc(t1, t0), 'cur': t0, 'cur_label': f'{Y} estimate'},
            'tiles': [[r[0], f'{r[2]:.0f} kt', sg(pc(r[2], r[1]), 1)] for r in rows[:4]],
            'summary': summary,
            'charts': [{'title': f'Harvest by basin, thousand tonnes gutted (square-root scale)', 'series': [[str(Y), '#c9d6cd'], [str(Y + 1), '#0d5a44']], 'groups': [{'label': r[0].split(' (')[0].replace(' Islands', ''), 'vals': [r[1], r[2]]} for r in rows], 'sqrt': True, 'dec': 0},
                       dict(no['charts'][1], title='Norway · ' + no['charts'][1]['title'])],
            'last_year': [], 'drivers': [[d[1], f'{d[0]} · {d[2]}', d[3]] for d in drivers],
            'basins': [{'name': r[0], 'cur': r[1], 'next': r[2], 'href': r[3], 'outlook': r[3].startswith('outlook') or r[3].startswith('scotland')} for r in rows],
            'sections': [], 'links': [['Norway outlook', 'outlook.html?b=no'], ['Chile outlook', 'outlook.html?b=cl'], ['Scotland outlook', 'scotland-outlook.html'], ['Faroe Islands outlook', 'outlook.html?b=fo']],
            'method': 'Sum of the basin outlooks. Scotland: our farm-based projection for the five main farmers (not the farmers\' plans). Faroe Islands, Canada, Tasmania and Iceland: the dashboard\'s own estimates until their outlook pages are built.'}
    gb.pop('_two')
    for o in (no, cl, gb, fo, ca, glob):
        json.dump(o, open(os.path.join(D, f"outlook_{o['basin']}.json"), 'w'), ensure_ascii=False, indent=0)
        print(o['basin'], o['headline']['value'], round(o['headline']['change'], 1))
    for x in glob['summary']:
        print(' *', x[:230])


if __name__ == '__main__':
    main()
