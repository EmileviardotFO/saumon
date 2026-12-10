"""Wellboats et navires de service au Chili (Global Fishing Watch, AIS) : escales 2023 -> aujourd'hui.

Source : API Global Fishing Watch v3, jeu 'public-global-port-visits-events' (escales detectees par GFW a
partir de l'AIS ; les 'anchorages' incluent les usines, les ports et les points d'arret pres des fermes).
On garde les navires classes 'carrier' et 'cargo' par GFW dans la zone salmonicole (41-55.5 S).
Sortie : data/chile_wellboats_raw.json (escales compactes + fiche des navires). Les mois anciens sont
gardes en cache, seuls les 2 derniers mois sont relus.

Le resume (data/chile_wellboats.json, option --resume) donne deux estimations a partir des escales :
  - ll_estimate : production des usines de Los Lagos, toutes especes (bulletins INE) ; controle secondaire ;
  - cl_harvest  : recolte nationale de saumon atlantique (rapports mensuels Subpesca), la mesure de reference,
                  avec son test a l'aveugle et la charge par trajet. ll_revised = chiffres INE revises un an apres.
"""
import os, re, json, math, time, datetime as dt, requests
from collections import Counter, defaultdict

OUT = 'data/chile_wellboats_raw.json'
B = 'https://gateway.api.globalfishingwatch.org/v3'
PV = 'public-global-port-visits-events:latest'
POLY = {'type': 'Polygon', 'coordinates': [[[-75.8, -55.5], [-69.5, -55.5], [-69.5, -40.9], [-75.8, -40.9], [-75.8, -55.5]]]}
START = (2023, 1)


def token():
    for k in ('GFW_TOKEN', 'GGLOBALFISHING_KEY', 'GLOBALFISHING_KEY', 'S_GGLOBALFISHING_KEY'):
        if os.environ.get(k):
            return os.environ[k].strip()
    raise SystemExit('pas de cle GFW')


H = {'Authorization': f'Bearer {token()}'}


def req(method, path, **kw):
    for i in range(5):
        try:
            r = requests.request(method, B + path, headers=H, timeout=180, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(10 * (i + 1)); continue
            return r
        except requests.RequestException:
            time.sleep(10 * (i + 1))
    return r


def month_events(y, m, vt):
    a = dt.date(y, m, 1); b = (a + dt.timedelta(days=32)).replace(day=1)
    out, off = [], 0
    while True:
        r = req('POST', '/events', params={'limit': 500, 'offset': off},
                json={'datasets': [PV], 'startDate': a.isoformat(), 'endDate': b.isoformat(), 'geometry': POLY, 'vesselTypes': [vt]})
        if not r.ok:
            raise RuntimeError(f'{y}-{m} {vt} HTTP {r.status_code} {r.text[:200]}')
        j = r.json(); out += j.get('entries', [])
        if not j.get('entries') or not j.get('nextOffset'):
            return out
        off = j['nextOffset']


def main():
    old = json.load(open(OUT)) if os.path.exists(OUT) else {'months': {}, 'vessels': {}}
    today = dt.date.today()
    keep_until = (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)  # mois precedent relu aussi
    months, vessels = old.get('months', {}), old.get('vessels', {})
    y, m = START
    while (y, m) <= (today.year, today.month):
        key = f'{y}-{m:02d}'
        if key in months and dt.date(y, m, 1) < keep_until:
            pass
        else:
            rows = []
            for vt in ('CARRIER', 'CARGO'):
                for e in month_events(y, m, vt):
                    v = e.get('vessel') or {}; pv = e.get('port_visit') or {}
                    an = pv.get('intermediateAnchorage') or pv.get('startAnchorage') or {}
                    p = e.get('position') or {}
                    if e.get('start', '')[:7] != key:
                        continue  # evite les doublons entre mois
                    vessels.setdefault(v.get('id'), {'name': v.get('name'), 'ssvid': v.get('ssvid'), 'flag': v.get('flag'), 'type': v.get('type')})
                    rows.append([v.get('id'), e.get('start', '')[:16], e.get('end', '')[:16], round(p.get('lat', 0), 3), round(p.get('lon', 0), 3),
                                 an.get('name'), an.get('id'), round(pv.get('durationHrs') or 0, 1)])
            months[key] = rows
            print(key, len(rows), 'escales')
        m += 1
        if m == 13:
            y, m = y + 1, 1
    # fiche registre (tonnage, longueur) pour les navires qui n'en ont pas
    for vid, v in vessels.items():
        if 'gt' in v or not vid:
            continue
        r = req('GET', f'/vessels/{vid}', params={'dataset': 'public-global-vessel-identity:latest'})
        gt = ln = imo = built = None
        if r is not None and r.ok:
            j = r.json()
            for ri in j.get('registryInfo') or []:
                gt = gt or ri.get('tonnageGt'); ln = ln or ri.get('lengthM'); imo = imo or ri.get('imo')
        v.update(gt=gt, len=ln, imo=imo)
    json.dump({'meta': {'source': 'Global Fishing Watch API v3, public-global-port-visits-events (AIS)', 'url': 'https://globalfishingwatch.org/our-apis/',
                        'built': today.isoformat(), 'fields': ['vessel_id', 'start', 'end', 'lat', 'lon', 'anchorage', 'anchorage_id', 'hours']},
               'vessels': vessels, 'months': months}, open(OUT, 'w'), separators=(',', ':'))
    print('navires', len(vessels), 'escales', sum(len(x) for x in months.values()))
    summarize()


WBRE = re.compile(r'^(PATAGON|GRIP |ORCA |RONIA|RONJA|SEI|INTER |RIO DULCE|CACIQUE|ALCANTARA|LOKI|FORSETI|VALI|TYR|SAGA|BRUDANES|BUCALEMU|DON LUIS|FAEROY|DONA CLAUDINA)')
SERIES = (('PATAGON', 'Patagon series'), ('ORCA', 'Naviera Orca'), ('GRIP', 'Grip (Aquaship)'), ('RONIA', 'Ronja (Sølvtrans)'), ('RONJA', 'Ronja (Sølvtrans)'),
          ('SEI', 'Sei- series'), ('INTER', 'Inter series'), ('RIO DULCE', 'Rio Dulce'))


def region(lat):
    return 'LL' if lat > -43.75 else ('AY' if lat > -49 else 'MA')


def fit(xs, ys):
    n = len(xs); mx = sum(xs) / n; my = sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return my - b * mx, b


def corr(a, b):
    n = len(a); ma = sum(a) / n; mb = sum(b) / n
    va = sum((x - ma) ** 2 for x in a); vb = sum((y - mb) ** 2 for y in b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def national_harvest():
    """Recolte nationale de saumon atlantique par mois, en kt : difference des cumuls depuis janvier des rapports
    mensuels de Subpesca (data/chile_subpesca.json). Un mois dont le cumul precedent manque est saute."""
    cum = {}
    try:
        for r in json.load(open('data/chile_subpesca.json')).get('reports', []):
            v = ((r.get('species') or {}).get('salar') or {}).get('cum_kt')
            if r.get('k') and v:
                cum[int(r['k'])] = float(v)
    except Exception as e:  # noqa: BLE001
        print('ATTENTION rapports Subpesca illisibles', repr(e)[:100])
    out, gaps = {}, {}
    for k, v in sorted(cum.items()):
        y, m = divmod(k, 100)
        if m == 1:
            out[f'{y}-01'] = round(v, 1)
        elif k - 1 in cum and v > cum[k - 1]:
            out[f'{y}-{m:02d}'] = round(v - cum[k - 1], 1)
        elif m > 2 and k - 2 in cum and v > cum[k - 2]:
            # un rapport manque : on ne connait que la somme des deux mois ; moyenne gardee a part (pas dans le test)
            gaps[f'{y}-{m - 1:02d}'] = gaps[f'{y}-{m:02d}'] = round((v - cum[k - 2]) / 2, 1)
    return out, gaps


def harvest_estimate(HG, stops_ll, atl, cur_month):
    """Recolte nationale d'atlantique estimee par les bateaux. Deux droites, ajustees sur les mois publies :
    toutes les escales de Los Lagos, et les trajets classes « atlantique » de Los Lagos ; l'estimation est leur
    moyenne. Erreur testee a l'aveugle : chaque mois est estime avec les seuls mois precedents (a partir du 9e).
    Charge par trajet = recolte / trajets d'atlantique des trois regions : si elle derive, comparer les trajets a
    ceux d'un an plus tot trompe."""
    H, gaps = HG
    X = (stops_ll, atl['LL'])
    ks = sorted(k for k in H if all(x.get(k) for x in X))
    if len(ks) < 10:
        return None
    def pred(keys, k):
        ps = []
        for x in X:
            a, b = fit([x[q] for q in keys], [H[q] for q in keys]); ps.append(a + b * x[k])
        return sum(ps) / len(ps)
    test = [(k, pred(ks[:i], k), H[k]) for i, k in enumerate(ks) if i >= 8]
    err = [abs(p / t - 1) for _, p, t in test]
    naive = [abs(H[ks[i - 1]] / H[ks[i]] - 1) for i in range(8, len(ks))]
    est = {k: round(pred(ks, k), 1) for k in sorted(stops_ll) if k > ks[-1] and k < cur_month and all(x.get(k) for x in X)}
    trips = lambda k: sum(atl[r].get(k, 0) for r in ('LL', 'AY', 'MA'))
    return {'unit': 'kt, national Atlantic salmon harvest (Subpesca monthly reports, cumulative figures differenced)',
            'official': {k: H[k] for k in sorted(H)}, 'official_two_month_avg': gaps, 'estimate': est,
            'fit': {'n': len(ks), 'n_test': len(test), 'mape': round(sum(err) / len(err), 3), 'worst': round(max(err), 3),
                    'bias': round(sum(p / t - 1 for _, p, t in test) / len(test), 3), 'naive_mape': round(sum(naive) / len(naive), 3)},
            'test': [[k, round(p, 1), t] for k, p, t in test],
            'per_trip_t': {k: round(1000 * H[k] / trips(k)) for k in sorted(H) if trips(k)},
            'note': 'Estimate = mean of two lines fitted on published months: all wellboat stops in Los Lagos, and stops classified Atlantic in Los Lagos. '
                    'Blind test: each month estimated from earlier months only. per_trip_t = harvest per Atlantic stop (three regions), tonnes. '
                    'official_two_month_avg: months whose report is missing, half of the two-month total (not used in the fit).'}


def summarize():
    """data/chile_wellboats.json : ce que la page affiche (escales par region, pouls hebdomadaire, estimation de la
    recolte des usines de Los Lagos, points les plus frequentes, flotte)."""
    d = json.load(open(OUT)); V = d['vessels']
    wb = {k for k, v in V.items() if v.get('flag') == 'CHL' and (v.get('type') == 'carrier' or WBRE.match(v.get('name') or ''))}
    ev = sorted([e for m in d['months'].values() for e in m if e[0] in wb], key=lambda e: e[1])
    last = max(e[2] for e in ev); lastd = dt.datetime.fromisoformat(last)
    cur_month = last[:7]
    mon = {r: Counter() for r in ('LL', 'AY', 'MA')}; wk = {r: Counter() for r in ('LL', 'AY', 'MA')}
    for e in ev:
        r = region(e[3]); mon[r][e[1][:7]] += 1
        y, w, _ = dt.date.fromisoformat(e[1][:10]).isocalendar(); wk[r][f'{y}-W{w:02d}'] += 1
    R = json.load(open('data/chile_regional.json'))
    LL = {k: sum(v['t'].values()) for k, v in R['los_lagos'].items()}
    MA = {k: sum(v['t'].values()) for k, v in R['magallanes'].items()}
    ks = sorted(k for k in LL if mon['LL'][k]); xs = [mon['LL'][k] for k in ks]; ys = [LL[k] for k in ks]
    a, b = fit(xs, ys)
    # estimation : moyenne de l'ajustement et de l'evolution sur un an ; erreur testee mois par mois a l'aveugle
    errs = []
    for i, k in enumerate(ks):
        ly = f'{int(k[:4]) - 1}{k[4:]}'
        if ly not in LL or not mon['LL'][ly]:
            continue
        a2, b2 = fit(xs[:i] + xs[i + 1:], ys[:i] + ys[i + 1:])
        e = ((a2 + b2 * xs[i]) + LL[ly] * xs[i] / mon['LL'][ly]) / 2
        errs.append(abs(e / ys[i] - 1))
    est = {}
    for k in sorted(mon['LL']):
        if k in LL or k >= cur_month or k < max(LL):
            continue
        ly = f'{int(k[:4]) - 1}{k[4:]}'
        g = a + b * mon['LL'][k]
        est[k] = round((g + LL[ly] * mon['LL'][k] / mon['LL'][ly]) / 2) if ly in LL and mon['LL'][ly] else round(g)
    km = sorted(k for k in MA if mon['MA'][k])
    # points d'escale : 30 derniers jours contre la meme fenetre un an plus tot, concessions voisines
    S = [s for s in json.load(open('data/chile_sites.json'))['sites'] if s['lat'] < -40.5]
    def holders(la, lo, km_=6):
        c = Counter()
        for s in S:
            if abs(s['lat'] - la) > 0.1:
                continue
            if math.hypot((s['lon'] - lo) * 111 * math.cos(math.radians(la)), (s['lat'] - la) * 111) < km_ and s['h'] != 'Other':
                c[s['h']] += 1
        return [h for h, _ in c.most_common(3)]
    cur, prv, pos = Counter(), Counter(), {}
    for e in ev:
        age = (lastd - dt.datetime.fromisoformat(e[1])).days
        if age < 30: cur[e[5]] += 1
        elif 365 <= age < 395: prv[e[5]] += 1
        pos[e[5]] = (e[3], e[4])
    hot = [{'a': x, 'reg': region(pos[x][0]), 'cur': cur[x], 'prv': prv[x], 'lat': pos[x][0], 'lon': pos[x][1], 'near': holders(*pos[x])}
           for x in set(cur) | set(prv) if x and cur[x] + prv[x] >= 8]
    hot.sort(key=lambda h: -(h['cur'] + h['prv']))
    # flotte par serie de noms
    fl = defaultdict(lambda: {'boats': [], 'active': 0, 'cur': 0, 'prv': 0})
    by = defaultdict(list)
    for e in ev: by[e[0]].append(e)
    for vid, es in by.items():
        n = V[vid].get('name') or V[vid].get('ssvid')
        ser = next((lab for p, lab in SERIES if (n or '').startswith(p)), 'Others')
        c = sum(1 for e in es if (lastd - dt.datetime.fromisoformat(e[1])).days < 30)
        p = sum(1 for e in es if 365 <= (lastd - dt.datetime.fromisoformat(e[1])).days < 395)
        f = fl[ser]; f['boats'].append([n, c]); f['active'] += c > 0; f['cur'] += c; f['prv'] += p
    for f in fl.values(): f['boats'].sort(key=lambda x: -x[1])
    # espece : chaque escale est rattachee a la concession la plus proche (3 km) ; l'espece du centre vient des cycles
    # termines (Sernapesca, loi 21.532) et des autorisations de mise a l'eau (resolutions de densite Subpesca, qui
    # annoncent le cycle suivant). Les escales aux usines et aux ports, ou pres d'un centre sans espece connue, restent a part.
    SPN = {'salar': 'Atlantic', 'coho': 'Coho', 'trucha': 'Trout', 'Atlantic': 'Atlantic', 'Coho': 'Coho', 'Trout': 'Trout'}
    hist = defaultdict(list)                     # centre -> [(date d'effet AAAA-MM, espece)]
    try:
        for code, cyl in json.load(open('data/chile_cycles.json')).get('centre_species', {}).items():
            for a, b, sp in cyl:
                if sp in SPN and (a or b): hist[str(code)].append(((a or b)[:7], SPN[sp]))
    except Exception as e:  # noqa: BLE001
        print('cycles illisibles', repr(e)[:100])
    try:
        for r in json.load(open('data/chile_subpesca.json')).get('resolutions', []):
            for x in r.get('rows', []):
                if x.get('sp') in SPN and x.get('centre') and r.get('date'):
                    hist[str(x['centre'])].append((r['date'][:7], SPN[x['sp']]))
    except Exception as e:  # noqa: BLE001
        print('resolutions illisibles', repr(e)[:100])
    for v in hist.values(): v.sort()
    grid = defaultdict(list)
    for s_ in S: grid[(round(s_['lat'], 1), round(s_['lon'], 1))].append(s_)
    def species_at(la, lo, when):
        best = None
        for dy in (-0.1, 0, 0.1):
            for dx in (-0.1, 0, 0.1):
                for s_ in grid.get((round(la + dy, 1), round(lo + dx, 1)), []):
                    dd = math.hypot((s_['lon'] - lo) * 111 * math.cos(math.radians(la)), (s_['lat'] - la) * 111)
                    if dd < 3 and str(s_['code']) in hist and (best is None or dd < best[0]): best = (dd, str(s_['code']))
        if not best:
            return None
        h = hist[best[1]]
        prev = [sp for d0, sp in h if d0 <= when]
        return prev[-1] if prev else h[0][1]
    spm = {sp: {r: Counter() for r in ('LL', 'AY', 'MA')} for sp in ('Atlantic', 'Coho', 'Trout')}
    spsame = {sp: {r: {'month': 0, 'month_ly': 0, 'ytd': 0, 'ytd_ly': 0} for r in ('LL', 'AY', 'MA')} for sp in spm}
    n_cls = 0
    cut0 = (lastd.replace(year=lastd.year - 1)).isoformat()[:16]
    for e in ev:
        sp = species_at(e[3], e[4], e[1][:7])
        if not sp and region(e[3]) == 'MA':
            sp = 'Atlantic'                 # Magallanes : elevage en mer presque uniquement d'atlantique
        if not sp:
            continue
        n_cls += 1; r = region(e[3]); t = e[1]
        spm[sp][r][t[:7]] += 1
        if t[:4] == last[:4]:
            spsame[sp][r]['ytd'] += 1
            if t[:7] == cur_month: spsame[sp][r]['month'] += 1
        elif t[:4] == cut0[:4] and t <= cut0:
            spsame[sp][r]['ytd_ly'] += 1
            if t[:7] == cut0[:7]: spsame[sp][r]['month_ly'] += 1
    print('escales classees par espece :', n_cls, 'sur', len(ev), '; centres avec espece :', len(hist))
    # comparaison a jours egaux : le mois en cours et le cumul de l'annee, arretes a la meme date un an plus tot
    cut_ly = (lastd.replace(year=lastd.year - 1)).isoformat()[:16]
    same = {r: {'month': 0, 'month_ly': 0, 'ytd': 0, 'ytd_ly': 0} for r in ('LL', 'AY', 'MA')}
    for e in ev:
        r = region(e[3]); t = e[1]
        if t[:4] == last[:4]:
            same[r]['ytd'] += 1
            if t[:7] == cur_month: same[r]['month'] += 1
        elif t[:4] == cut_ly[:4] and t <= cut_ly:
            same[r]['ytd_ly'] += 1
            if t[:7] == cut_ly[:7]: same[r]['month_ly'] += 1
    # mois en cours : projection proportionnelle = production officielle du meme mois un an plus tot
    # x escales du mois a ce jour / escales des memes jours un an plus tot
    proj = None
    ly_m = f'{int(cur_month[:4]) - 1}{cur_month[4:]}'
    if cur_month not in LL and ly_m in LL and same['LL']['month_ly'] >= 50 and lastd.day >= 7:
        ratio = same['LL']['month'] / same['LL']['month_ly']
        est[cur_month] = round(LL[ly_m] * ratio)
        proj = {'month': cur_month, 'to_day': lastd.day, 'stops': same['LL']['month'], 'stops_ly': same['LL']['month_ly'],
                'ratio': round(ratio, 3), 'official_ly': LL[ly_m]}
    # production des usines de Los Lagos par espece (INE / Sernapesca) ; mois estimes : total estime par les
    # bateaux x part de l'espece le meme mois un an plus tot (les bateaux ne distinguent pas les especes)
    SPS = ('atlantic', 'coho', 'trout')
    ll_sp = {sp: {k: v['t'].get(sp, 0) for k, v in sorted(R['los_lagos'].items())} for sp in SPS}
    ll_sp_est = {sp: {} for sp in SPS}
    for k, tot in est.items():
        ly = f'{int(k[:4]) - 1}{k[4:]}'
        if ly in LL and LL[ly]:
            for sp in SPS:
                ll_sp_est[sp][k] = round(tot * ll_sp[sp].get(ly, 0) / LL[ly])
    # exportations par espece (douanes, poids produit), un mois de retard : controle plus rapide que l'INE
    exp_sp = {sp: {} for sp in SPS}
    try:
        for k, m_ in json.load(open('data/chile_customs.json'))['months'].items():
            kk = f'{k[:4]}-{k[4:]}'
            for key, v in (m_.get('species_form') or {}).items():
                sp = key.split('|')[0]
                if sp in exp_sp: exp_sp[sp][kk] = round(exp_sp[sp].get(kk, 0) + v[0])
    except Exception as e:  # noqa: BLE001
        print('douanes illisibles', repr(e)[:100])
    # recolte nationale d'atlantique (Subpesca) : la mesure que les bateaux transportent ; la production des usines
    # de Los Lagos (INE) reste affichee et sert de controle
    cl_h = harvest_estimate(national_harvest(), mon['LL'], spm['Atlantic'], cur_month)
    ll_rev = {k: sum(v['rev'].values()) for k, v in sorted(R['los_lagos'].items()) if v.get('rev')}
    out = {'meta': {'built': dt.date.today().isoformat(), 'last': last, 'boats': len(by), 'source': d['meta']['source'],
                    'note': 'Wellboat stops (port visits detected from AIS by Global Fishing Watch) in the Chilean salmon area, 41-55.5 S.'},
           'same_days': same, 'll_projection': proj,
           'll_species': ll_sp, 'll_species_estimate': ll_sp_est, 'exports_species': {sp: dict(sorted(v.items())) for sp, v in exp_sp.items()},
           'species': {sp: {r: dict(sorted(c.items())) for r, c in v.items()} for sp, v in spm.items()}, 'species_same_days': spsame,
           'species_cover': {'classified': n_cls, 'all': len(ev), 'centres': len(hist)},
           'stops': {r: dict(sorted(c.items())) for r, c in mon.items()}, 'weeks': {r: dict(sorted(c.items())) for r, c in wk.items()},
           'll_official': LL, 'll_estimate': est, 'll_revised': ll_rev, 'cl_harvest': cl_h,
           'll_fit': {'r': round(corr(xs, ys), 3), 'n': len(ks), 'mape': round(sum(errs) / len(errs), 3) if errs else None, 'n_test': len(errs)},
           'ma_official': MA, 'ma_fit': {'r': round(corr([mon['MA'][k] for k in km], [MA[k] for k in km]), 3), 'n': len(km)} if len(km) > 3 else None,
           'hot': hot[:25], 'fleet': dict(sorted(fl.items(), key=lambda x: -x[1]['cur']))}
    json.dump(out, open('data/chile_wellboats.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('resume ecrit : estimation', est, 'r', out['ll_fit'])
    if cl_h:
        print('recolte nationale atlantique : estimation', cl_h['estimate'], cl_h['fit'])


if __name__ == '__main__':
    import sys
    summarize() if '--resume' in sys.argv else main()
