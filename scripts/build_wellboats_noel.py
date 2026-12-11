#!/usr/bin/env python3
"""
data/wellboats_noel.json : activite des wellboats norvegiens autour de Noel et du Nouvel An, jour par jour,
saison par saison (une saison = du 10 novembre de l'annee N au 15 janvier de N+1). Sert a repondre a la question
« combien de jours les Norvegiens abattent-ils la semaine de Noel et la suivante ? ».

Deux mesures par jour (date de debut du passage, heure UTC de BarentsWatch) :
  - passages des wellboats et bateaux d'abattage sur les fermes de saumon (tous motifs confondus : recolte, tri,
    traitement, smolts ; l'etat des fermes ne remonte pas avant octobre 2023, on ne classe donc pas) ;
  - livraisons aux cages d'attente des abattoirs (le signal le plus proche de l'abattage : le poisson livre le jour J
    est abattu le jour meme ou le lendemain).
Pour chaque mesure : nombre de passages et nombre de bateaux distincts. La reference « jour normal » est la moyenne
par jour de semaine du 17 novembre au 14 decembre de la meme saison.

Lit    : data/data.json (bw_register : fermes, cages d'attente), data/wellboats_hist.json (annees deja collectees
         par build_wellboats.py), data/wellboats_noel.json (saisons deja faites).
Source : API fiskehelse de BarentsWatch pour les annees absentes de wellboats_hist.json
         (/v1/geodata/fishhealth/locality/{no}/vessel/{annee}), secrets BW_CLIENT_ID / BW_CLIENT_SECRET.
Ecrit  : data/wellboats_noel.json.

Idempotent : une saison terminee et complete n'est plus relue. Les saisons manquantes sont lues de la plus recente
a la plus ancienne, dans la limite d'un budget de temps (le reste au passage suivant). Sans cles BarentsWatch, seules
les saisons presentes dans wellboats_hist.json sont calculees.

    BW_CLIENT_ID=... BW_CLIENT_SECRET=... python3 scripts/build_wellboats_noel.py [--depuis 2017] [--minutes 25]
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'wellboats_noel.json')
HIST = os.path.join(ROOT, 'data', 'wellboats_hist.json')
J = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


def arg(name, default):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def window(s):
    return dt.date(s, 11, 10), dt.date(s + 1, 1, 15)


def fetch_year(locs, year, T, kinds, bw):
    """passages W / S d'une annee pour une liste de lokaliteter ; renvoie (lignes, nombre de reponses obtenues)"""
    def one(no):
        js = bw.get(f'/v1/geodata/fishhealth/locality/{no}/vessel/{year}', T)
        if js is None:
            return None
        res = []
        for w in js:
            for v in w.get('vesselVisits') or []:
                if not (kinds.get(v.get('mmsi')) or v.get('isWellboat') or v.get('isSlaughterBoat')):
                    continue
                a = v.get('startTime')
                if a:
                    res.append([int(no), int(v['mmsi']), a[:16]])
        return res
    rows, ok = [], 0
    with cf.ThreadPoolExecutor(8) as ex:
        for r in ex.map(one, locs):
            if r is not None:
                ok += 1; rows += r
    return rows, ok


def daily(rows, s):
    """{jour: [passages, bateaux distincts]} dans la fenetre de la saison ; doublons (ferme, bateau, debut) retires"""
    d0, d1 = window(s)
    seen, n, boats = set(), {}, {}
    for no, mm, start in rows:
        key = (no, mm, start)
        if key in seen:
            continue
        seen.add(key)
        try:
            d = dt.date.fromisoformat(start[:10])
        except ValueError:
            continue
        if d0 <= d <= d1:
            k = d.isoformat(); n[k] = n.get(k, 0) + 1; boats.setdefault(k, set()).add(mm)
    return {k: [n[k], len(boats[k])] for k in n}


def season(s, farm, cage, last_day):
    """assemble une saison : jours, reference par jour de semaine, bilan des semaines de Noel et du Nouvel An"""
    d0, d1 = window(s)
    days = {}
    d = d0
    while d <= min(d1, last_day):
        k = d.isoformat(); f = farm.get(k, [0, 0]); c = cage.get(k, [0, 0]) if cage is not None else [None, None]
        days[k] = f + c; d += dt.timedelta(days=1)
    base = [[0.0, 0.0, 0.0, 0.0] for _ in range(7)]; cnt = [0] * 7
    d = dt.date(s, 11, 17)
    while d <= dt.date(s, 12, 14) and d.isoformat() in days:
        v = days[d.isoformat()]; cnt[d.weekday()] += 1
        for i in range(4):
            base[d.weekday()][i] += v[i] or 0
        d += dt.timedelta(days=1)
    base = [[(round(x / cnt[i], 1) if cnt[i] and (n < 2 or cage is not None) else None) for n, x in enumerate(base[i])] for i in range(7)]
    # semaine ISO qui contient le 24 decembre, et la suivante : part d'une semaine normale (passages)
    wk = {}
    if all(b[0] is not None for b in base):
        eve = dt.date(s, 12, 24); mon = eve - dt.timedelta(days=eve.weekday())
        for name, start in (('christmas', mon), ('new_year', mon + dt.timedelta(days=7))):
            ks = [(start + dt.timedelta(days=i)).isoformat() for i in range(7)]
            if not all(k in days for k in ks):
                continue
            w = {'from': ks[0], 'to': ks[6], 'iso_week': start.isocalendar()[1]}
            for label, i in (('farm', 0), ('cage', 2)):
                tot = sum(b[i] or 0 for b in base)
                if tot and days[ks[0]][i] is not None:
                    w[label + '_pct'] = round(100 * sum(days[k][i] for k in ks) / tot)
                    # jours « actifs » : au moins la moitie du jour de semaine normal
                    w[label + '_active_days'] = [J[n] for n, k in enumerate(ks) if base[n][i] and days[k][i] >= 0.5 * base[n][i]]
            wk[name] = w
    return {'eve_weekday': J[dt.date(s, 12, 24).weekday()], 'days': days, 'base': base, 'weeks': wk}


def main():
    t0 = time.time()
    first = arg('--depuis', 2017); budget = arg('--minutes', 25) * 60
    today = dt.date.today(); Y = today.year
    reg = (json.load(open(os.path.join(ROOT, 'data', 'data.json'), encoding='utf-8')).get('bw_register') or {})
    farms = sorted(reg.get('site_po', {}), key=int)
    cages = [str(c['no']) for c in reg.get('slaughter_cages') or []]
    hist = json.load(open(HIST, encoding='utf-8')) if os.path.exists(HIST) else {}
    out = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    seasons = out.get('seasons', {})

    # annees deja collectees par build_wellboats.py : [ferme, annee, semaine, mmsi, type, debut, heures] -> [ferme, mmsi, debut]
    def slim(rows):
        return [[r[0], r[3], r[5]] for r in rows if r[5]]
    have_f = {int(y): slim(v) for y, v in (hist.get('years') or {}).items()}
    cur = hist.get('current') or {}
    if cur.get('rows'):
        have_f[int(cur['year'])] = slim(cur['rows'])
    have_c = {int(y): slim(v) for y, v in (hist.get('cages') or {}).items()}

    bw = T = kinds = None
    dead = []   # rempli au premier echec : on ne reessaie pas a chaque annee

    def api():
        """ouvre l'API BarentsWatch a la premiere annee manquante ; False si les cles ou la connexion manquent"""
        nonlocal bw, T, kinds
        if T:
            return True
        if dead:
            return False
        dead.append(1)
        if not (os.environ.get('BW_CLIENT_ID') and os.environ.get('BW_CLIENT_SECRET')):
            print('ATTENTION : pas de cles BarentsWatch, les annees absentes de wellboats_hist.json sont sautees'); return False
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import build_wellboats as bw_
            bw = bw_; T = bw.token()
            V = bw.get('/v1/geodata/fishhealth/vessels', T) or []
            kinds = {v['mmsi']: 1 for v in V if v.get('isWellboat') or v.get('isSlaughterBoat')}
            return True
        except Exception as e:
            print('ATTENTION : BarentsWatch injoignable :', str(e)[:200]); return False

    def year_rows(have, locs, y, what):
        """lignes d'une annee : deja collectees, sinon lues a l'API ; None si indisponible"""
        if y in have:
            return have[y]
        if y > Y or not locs or not api():
            return None
        t1 = time.time(); rows, ok = fetch_year(locs, y, T, kinds, bw)
        print(f'  {what} {y} : {len(rows)} passages, {ok}/{len(locs)} lokaliteter lues en {time.time() - t1:.0f} s')
        if ok < 0.8 * len(locs):
            print(f'ATTENTION : {what} {y} incomplet ({ok}/{len(locs)}), saison laissee pour le passage suivant'); return None
        have[y] = rows
        return rows

    last_s = Y if today >= dt.date(Y, 11, 10) else Y - 1
    stop = False
    for s in range(last_s, first - 1, -1):
        old = seasons.get(str(s)) or {}
        if old.get('final'):
            continue
        if stop or time.time() - t0 > budget:
            print(f'  budget de temps atteint : saison {s} et plus anciennes au passage suivant'); break
        f0, f1 = year_rows(have_f, farms, s, 'fermes'), (year_rows(have_f, farms, s + 1, 'fermes') if s + 1 <= Y else [])
        if f0 is None or f1 is None:
            continue
        c0, c1 = year_rows(have_c, cages, s, 'cages'), (year_rows(have_c, cages, s + 1, 'cages') if s + 1 <= Y else [])
        cage = daily(c0 + c1, s) if c0 is not None and c1 is not None else None
        farm = daily(f0 + f1, s)
        if not farm:
            # annee sans aucun passage : l'API ne remonte pas jusque-la, inutile d'aller plus loin
            print(f'  saison {s} : aucun passage, l\'historique BarentsWatch ne remonte pas plus loin')
            seasons[str(s)] = {'final': True, 'empty': True}; stop = True
        else:
            x = season(s, farm, cage, today - dt.timedelta(days=1))
            x['final'] = today > window(s)[1] + dt.timedelta(days=20) and cage is not None   # passages declares avec retard : on fige 20 jours apres
            seasons[str(s)] = x
            w = x['weeks'].get('christmas') or {}
            print(f'  saison {s} (24 dec. un {x["eve_weekday"]}) : semaine de Noel fermes {w.get("farm_pct")} %, cages {w.get("cage_pct")} % d\'une semaine normale ; jours actifs cages {w.get("cage_active_days")}')
        out = {'meta': {'built': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
                        'source': 'BarentsWatch fish health API: wellboat and slaughter-boat visits at salmon farms and at slaughterhouse waiting cages (AIS, Norwegian Coastal Administration)',
                        'days': 'date (UTC, start of visit) -> [farm visits, distinct boats at farms, waiting-cage deliveries, distinct boats at cages]',
                        'base': 'average per weekday (Mon..Sun) over 17 Nov - 14 Dec of the same season, same four columns',
                        'weeks': 'ISO week holding 24 Dec (christmas) and the next one (new_year): visits as % of a normal week; active days = at least half of the normal weekday',
                        'limits': 'Farm visits mix harvest, grading, treatments and smolt deliveries. Sites are those of the current register: farms and cages closed since are missing in older seasons. A fish delivered on day D is slaughtered on D or D+1.'},
               'seasons': {k: seasons[k] for k in sorted(seasons)}}
        json.dump(out, open(OUT, 'w', encoding='utf-8'), separators=(',', ':'))
    print(f'data/wellboats_noel.json : {sum(1 for v in seasons.values() if not v.get("empty"))} saisons, {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
