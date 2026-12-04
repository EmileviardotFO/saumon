#!/usr/bin/env python3
"""
Which farmers should have big fish to harvest in the next two months, zone by zone (Norway).

    python3 scripts/build_big_fish.py        -> data/big_fish.json  (no paid call: public data only)

Method
  1. Date of stocking of each site's current cycle: the end of its last fallow period, read from the weekly status of every
     site kept by update_barentswatch.py (data/bw_site_status.json: a = fish reported, f = fallow, - = no report).
  2. Weight of the fish on each site: the growth curve of its zone (live weight by months at sea, median of the 2019-2025
     generations of the Directorate's biomass register), at the site's age in one and two months.
  3. Chance that the site is harvested within about two months: measured on the history itself (share of sites of the same
     age that were emptied within 9 weeks, 2021 onwards), then combined with the share of fish of 6 kg gutted or more
     expected at the site's estimated weight (log-normal spread, CV 0.27, as elsewhere in the dashboard).
  4. Each company's share of a zone = its sites' capacity (MTB) x harvest chance x big-fish share, over the zone total.
  Research, broodstock, school and public licences are left out. Shares, not tonnes: the stock on each site is not public.
  5. Pace of each farmer: median length of its completed cycles in the zone since 2023 against the zone's (at least 8 cycles).
     A farmer that empties its sites sooner grows its fish faster (bigger smolts, better growth): its sites are aged accordingly.
"""
import collections
import datetime as dt
import io
import json
import math
import os
import re
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data', 'data.json')
STAT = os.path.join(ROOT, 'data', 'bw_site_status.json')
OUT = os.path.join(ROOT, 'data', 'big_fish.json')
GUT = 0.888
CV = 0.27
# Societes rattachees a leur groupe (le registre les liste a part) : Ocean Farming AS (Ocean Farm 1, a Håbranden) appartient a
# SalMar a 93,4 % ; Mariculture AS (Smart Fish Farm, site « Frøya » en mer de Norvege) est une filiale de SalMar Aker Ocean.
# Arctic Offshore Farming AS appartient a SalMar (heritee de NRS en 2022) : le registre range sous ce nom six fermes de SalMar
# de la zone 11, ou sont posees ses licences ; sans ce rattachement SalMar n'y avait plus que 2 fermes et 1 800 t en deux mois.
GROUPE = {'ocean farming as': 'SalMar', 'mariculture as': 'SalMar', 'arctic offshore farming as': 'SalMar'}
# Nom commercial des eleveurs que le registre liste sous leur raison sociale. Seuls les noms surs sont remplaces ; pour les
# autres on retire la forme juridique (AS, A/S, ANS) et les majuscules.
NOM = {'salaks produksjon as': 'Salaks', 'holmøy havbruk as': 'Holmøy (Eidsfjord Sjøfarm)', 'kleiva fiskefarm as': 'Kleiva',
       'gratanglaks as': 'Gratanglaks', 'lovundlaks sjø as': 'Lovundlaks', 'bolaks fjordbruk as': 'Bolaks',
       'flakstadvåg laks as': 'Flakstadvåg Laks', 'seashore sjø as': 'Seashore', 'firda havbruk as': 'Firda Seafood',
       'firda eiendom as': 'Firda Seafood', 'egil kristoffersen & sønner as': 'Egil Kristoffersen & Sønner',
       'as knutshaugfisk': 'Knutshaugfisk', 'marø havbruk a/s': 'Marø Havbruk', 'biomar a.s.': 'BioMar (research)',
       'ewos innovation as': 'Cargill (research)', 'falk og magnar vilnes ans': 'Vilnes'}


def nom_commercial(v):
    k = (v or '').lower()
    if k in GROUPE: return GROUPE[k]
    if k in NOM: return NOM[k]
    if v and v.upper() == v:                       # raison sociale en majuscules : on la nettoie
        t = re.sub(r'^AS\s+|\s+(AS|A/S|ASA|ANS|SA)$', '', v.strip()).title()
        return re.sub(r'\b(Og|I|Av)\b', lambda m: m.group(0).lower(), t)
    return v
# Sites qui recoivent des poissons deja grands, transferes d'un autre site : leur cycle commence avec des poissons de plusieurs mois.
# Havfarm 1 « Jostein Albert » (Nordlaks, site 39777 Ytre Hadseløya) recoit des saumons d'environ 2 kg -> environ 9 mois de croissance.
DECALAGE = {'39777': 9.0}
SITES_LARGE = {'39777': 'Havfarm 1 "Jostein Albert" (Nordlaks)', '33757': 'Ocean Farm 1 (SalMar, Ocean Farming AS)',
               '45196': 'Smart Fish Farm (SalMar Aker Ocean, Mariculture AS) — not stocked yet'}
PAS_COMMERCIAL = re.compile(r'fylkeskommune|akademi|\bfou\b|forskning|genetics|aquagen|stamfisk|benchmark|inkubator|universitet|skole|'
                            r'visning|havforskning|nofima|rogn|polarfeed', re.I)


def p_big(w_live, lo=6.0):
    if not w_live: return 0.0
    s2 = math.log(1 + CV * CV)
    z = (math.log(lo / GUT) - (math.log(w_live) - s2 / 2)) / math.sqrt(s2)
    return 1 - 0.5 * (1 + math.erf(z / math.sqrt(2)))


def main():
    d = json.load(io.open(DATA, encoding='utf-8'))
    st = json.load(io.open(STAT, encoding='utf-8'))
    R, C = d['bw_register'], d['cohort']
    R['site_org'] = {k: nom_commercial(v) for k, v in R['site_org'].items()}
    y0, w0 = map(int, st['first'].split('-'))
    n = max(len(v) for v in st['sites'].values())
    weeks = [dt.date.fromisocalendar(y0, w0, 1) + dt.timedelta(weeks=i) for i in range(n)]
    C_tout, st_tout, weeks_tout = C, {k: v for k, v in st['sites'].items()}, list(weeks)      # donnees completes, pour le controle apres coup
    # Simulation « comme a l'epoque » (BF_ASOF=AAAAMM, mois du registre) : registre jusqu'a ce mois, statut des sites jusqu'a la
    # publication de ce registre (vers le 20 du mois suivant). Les licences (titulaires, capacites) restent celles d'aujourd'hui.
    ASOF = int(os.environ.get('BF_ASOF') or 0)
    if ASOF:
        C = [c for c in C if c['year'] * 100 + c['month'] <= ASOF]; d['cohort'] = C
        y_, m_ = divmod(ASOF, 100); m_ += 1
        if m_ > 12: y_, m_ = y_ + 1, m_ - 12
        pub = dt.date(y_, m_, 20)
        k_ = sum(1 for w in weeks if w <= pub)
        st['sites'] = {k: v[:k_] for k, v in st['sites'].items()}
        n = k_; weeks = weeks[:n]
        yw_pub = pub.isocalendar()[0] * 100 + pub.isocalendar()[1]
        bw = d.get('bw_weekly') or {}
        if bw.get('site_dis'): bw['site_dis'] = [x for x in bw['site_dis'] if x[4] <= yw_pub]
    last = n - 1
    while last > 0 and not any(len(v) > last and v[last] in 'af' for v in st['sites'].values()): last -= 1

    # courbes de croissance par zone (poids vif selon l'age en mois)
    cur = collections.defaultdict(lambda: collections.defaultdict(list))
    for c in C:
        if not c['po'] or c['cohort'] < 2019 or not c['weight_kg'] or (c['stock'] or 0) < 50000: continue
        a = round(c['age_months'])
        if 0 <= a <= 30: cur[c['po']][a].append(c['weight_kg'])
    curve = {po: {a: statistics.median(v) for a, v in A.items() if len(v) >= 2} for po, A in cur.items()}

    def poids_stock(po, age):
        A = curve.get(po) or {}
        if not A: return None
        ks = sorted(A); a = age
        if a <= ks[0]: return A[ks[0]]
        if a >= ks[-1]: return A[ks[-1]]
        lo = max(k for k in ks if k <= a); hi = min(k for k in ks if k >= a)
        return A[lo] if hi == lo else A[lo] + (A[hi] - A[lo]) * (a - lo) / (hi - lo)

    def debut(s, i):
        # une ou deux semaines sans declaration ne vident pas une ferme (Nordlaks n'avait rien declare en semaine 48 de 2026 :
        # ses 20 fermes actives sortaient du classement) ; trois semaines de suite, si.
        while i < len(s) and i >= 1 and s[i] == '-' and 'a' in s[max(0, i - 2):i] and 'f' not in s[max(0, i - 2):i]: i -= 1
        if i >= len(s) or s[i] != 'a': return None
        j, gap, k = i, 0, i
        while k >= 0:
            if s[k] == 'a': gap, j = 0, k
            elif s[k] in 'f-':
                gap += 1
                if gap >= 3: return j
            else: return None
            k -= 1
        return None

    def vide(s, i, h):
        run = 0
        for k in range(i + 1, min(len(s), i + 1 + h)):
            run = run + 1 if s[k] in 'f-' else 0
            if run >= 3: return True
        return False

    commercial = lambda site: not PAS_COMMERCIAL.search(R['site_org'].get(site) or '')
    # Poids des poissons d'un site : la moyenne des poissons encore en mer a un age donne est biaisee vers le bas (les sites qui
    # poussent le plus vite sont abattus les premiers). On apprend donc, zone par zone, le poids reellement abattu au moment ou les
    # sites se vident : pour chaque vidage depuis 2021, le poids moyen abattu de sa generation dans sa zone ce mois-la, selon le
    # temps passe en mer. Teste sur 2025-2026 avec une courbe apprise sur 2021-2024 : 0,49 kg d'erreur moyenne, contre 1,15 kg
    # (et 1,1 kg de sous-estimation) pour l'ancienne courbe.
    HW = {(c['po'], c['cohort'], c['year'] * 100 + c['month']): c['harv_kg'] / c['harv_stk']
          for c in C if c['po'] and c['harv_stk'] and c['harv_kg'] and c['harv_stk'] > 20000}
    ev = collections.defaultdict(lambda: collections.defaultdict(list))
    for site, s_ in st['sites'].items():
        po = R['site_po'].get(site)
        if not po: continue
        for k in range(1, last + 1):
            if s_[k] in 'f-' and s_[k - 1] == 'a' and s_[k:k + 3].count('a') == 0 and weeks[k] >= dt.date(2021, 1, 1):
                j = debut(s_, k - 1)
                if j is None: continue
                age = (weeks[k] - weeks[j]).days / 30.44
                hm = weeks[k - 1]; w = HW.get((po, weeks[j].year, hm.year * 100 + hm.month))
                if w and age >= 6:
                    ev[po][int(age)].append(w); ev[0][int(age)].append(w)
    def lisse(A):
        A = {a: statistics.median(v) for a, v in A.items() if len(v) >= 4}
        return {a: statistics.mean([A[b] for b in (a - 1, a, a + 1) if b in A]) for a in A}
    courbe_recolte = {po: lisse(A) for po, A in ev.items()}

    # Temperature : chaque site declare chaque semaine la temperature de son eau (BarentsWatch, gardee par update_barentswatch.py).
    # Un site plus chaud que sa zone a cumule plus de degres-jours et ses poissons sont plus lourds que la courbe de la zone, et
    # inversement. Ecart traduit en poids avec le modele de croissance thermique (W^(1/3) croit de TGC/1000 par degre-jour, W en g),
    # le TGC de chaque zone etant cale pour retrouver le poids abattu a 16 mois avec la temperature moyenne de la zone.
    ZT = {(r['y'], r['w'], r['po']): r['t'] for r in (d.get('bw_weekly') or {}).get('rows', []) if r.get('t') is not None}
    LIF = os.path.join(ROOT, 'data', 'bw_site_lice.json')
    SL = json.load(io.open(LIF, encoding='utf-8')) if os.path.exists(LIF) else {}
    TW = {tuple(map(int, k.split('-'))): i for i, k in enumerate(SL.get('weeks', []))}
    ST_T = SL.get('temp', {})
    TGC, TEMP_AMORTI = {}, 0.5
    for po in range(1, 14):
        tz = [t for (y_, w_, p_), t in ZT.items() if p_ == po and y_ >= 2023]
        H = courbe_recolte.get(po) if len(courbe_recolte.get(po) or {}) >= 6 else courbe_recolte.get(0) or {}
        w16 = H.get(16) or H.get(15) or H.get(17)
        if tz and w16:
            dd16 = statistics.mean(tz) * 16 * 30.44
            TGC[po] = 1000 * ((w16 * 1000) ** (1 / 3) - 100 ** (1 / 3)) / dd16
    def ajuste_temp(site, po, j, w):
        """-> (poids ajuste, ecart de degres-jours avec la zone, nombre de semaines avec une temperature du site)."""
        if not w or po not in TGC or site not in ST_T: return w, 0.0, 0
        serie, dd, nw = ST_T[site], 0.0, 0
        for k in range(j, last + 1):
            iy, iw = weeks[k].isocalendar()[:2]
            i = TW.get((iy, iw)); tz = ZT.get((iy, iw, po))
            if i is None or tz is None or i >= len(serie) or serie[i] is None: continue
            dd += (serie[i] - tz) * 7; nw += 1
        # effet amorti de moitie et borne a +/-15 % tant qu'il n'est pas valide sur les poids abattus (les temperatures declarees
        # varient selon la profondeur de mesure) ; a recaler quand quelques mois de temperatures par site seront archives
        r = (w * 1000) ** (1 / 3) + TEMP_AMORTI * TGC[po] / 1000 * dd
        w2_ = max(0.85 * w, min(1.15 * w, r ** 3 / 1000)) if r > 0 else w
        return w2_, dd, nw

    def poids(po, age):
        """Poids vif moyen attendu sur un site a ce temps en mer : courbe des poids a la recolte a partir de 12 mois, courbe du stock
        avant 8 mois, raccord progressif entre les deux."""
        H = courbe_recolte.get(po) if len(courbe_recolte.get(po) or {}) >= 6 else courbe_recolte.get(0) or {}
        def h(a):
            ks = sorted(H)
            if not ks: return None
            if a <= ks[0]: return H[ks[0]]
            if a >= ks[-1]: return H[ks[-1]]
            lo = max(k for k in ks if k <= a); hi = min(k for k in ks if k >= a)
            return H[lo] if hi == lo else H[lo] + (H[hi] - H[lo]) * (a - lo) / (hi - lo)
        ws, wh = poids_stock(po, age), h(age)
        if not wh: return ws
        if age >= 12: return wh                                   # phase de recolte : poids reellement abattus
        if age <= 8 or not ws: return ws                          # jeunes poissons : courbe du stock
        t = (age - 8) / 4; return (1 - t) * ws + t * wh           # raccord progressif entre 8 et 12 mois

    # probabilite d'etre vide sous 9 semaines selon l'age, mesuree sur l'historique (origines mensuelles depuis 2021)
    i0 = next(i for i, w in enumerate(weeks) if w >= dt.date(2021, 1, 1))
    hist = collections.defaultdict(lambda: [0, 0])
    for i in range(i0, last - 9, 4):
        for site, s in st['sites'].items():
            if not R['site_po'].get(site) or not commercial(site): continue
            j = debut(s, i)
            if j is None: continue
            b = min(26, int(((weeks[i] - weeks[j]).days / 30.44) // 2) * 2)
            hist[b][0] += 1; hist[b][1] += vide(s, i, 9)
    p_vide = {b: v[1] / v[0] for b, v in hist.items() if v[0] >= 30}
    pv = lambda age: p_vide.get(min(26, int(age // 2) * 2), 0.0)

    # rythme de chaque eleveur dans chaque zone : duree mediane de ses cycles termines depuis 2023 comparee a celle de la zone.
    # Des cycles plus courts sans maladie = poissons qui atteignent plus vite leur poids (gros smolts, bonne croissance) :
    # on vieillit alors leurs sites d'autant (age x rythme, borne entre 0,8 et 1,5 ; au moins 8 cycles termines).
    durees = collections.defaultdict(list)
    for site, s in st['sites'].items():
        po = R['site_po'].get(site)
        if not po or not commercial(site): continue
        for k in range(1, last + 1):
            if s[k] in 'f-' and s[k - 1] == 'a' and s[k:k + 3].count('a') == 0 and weeks[k] >= dt.date(2023, 1, 1):
                j = debut(s, k - 1)
                if j is not None and (weeks[k] - weeks[j]).days > 120: durees[(po, R['site_org'].get(site))].append((weeks[k] - weeks[j]).days / 30.44)
    zone_med = {}
    for (po, co), L in durees.items(): zone_med.setdefault(po, []).extend(L)
    zone_med = {po: statistics.median(L) for po, L in zone_med.items()}
    rythme = {k: max(0.8, min(1.5, zone_med[k[0]] / statistics.median(L))) for k, L in durees.items() if len(L) >= 8}
    now = weeks[last]
    yw_last = now.isocalendar()[0] * 100 + now.isocalendar()[1]
    en_cours = collections.defaultdict(set)                      # site -> maladies declarees encore en cours (dernieres 4 semaines)
    for x in (d.get('bw_weekly') or {}).get('site_dis', []):
        if x[4] >= yw_last - 4: en_cours[str(x[0])].add(x[2])
    s2 = math.log(1 + CV * CV)
    def part_t(w_live, lo, hi=None):                              # part du TONNAGE (vide) entre lo et hi kg vides
        if not w_live: return 0.0
        mu = math.log(w_live) - s2 / 2
        F = lambda g: 0.5 * (1 + math.erf(((mu + s2 - math.log(g / GUT)) / math.sqrt(s2)) / math.sqrt(2)))
        return F(lo) - (F(hi) if hi else 0)
    sites = []
    for site, s in st['sites'].items():
        po = R['site_po'].get(site)
        if not po or not commercial(site): continue
        j = debut(s, last)
        if j is None: continue
        age = (now - weeks[j]).days / 30.44 + DECALAGE.get(site, 0.0)
        f = rythme.get((po, R['site_org'].get(site)), 1.0)
        age_eq = age * f                                   # age equivalent dans la zone, au rythme de cet eleveur
        mal = en_cours.get(site, set())
        # ILA : vidage force plus tot (cycles -1,1 mois), poissons au poids de la zone sans bonus de rythme ;
        # PD : croissance ralentie et cycles plus longs (+1,1 mois). Ecarts mesures sur les cycles depuis 2023.
        age_h = age_eq + (1.1 if 'ILA' in mal else 0) - (1.1 if 'PD' in mal else 0)
        age_w = (age if 'ILA' in mal else age_eq) - (1.1 if 'PD' in mal else 0)
        w1, w2 = poids(po, age_w + f), poids(po, age_w + 2 * f)
        w1, _, _ = ajuste_temp(site, po, j, w1)
        w2, ddg, nwt = ajuste_temp(site, po, j, w2)
        big = max(p_big(w1), p_big(w2))
        s5 = max(p_big(w1, 5) - p_big(w1), p_big(w2, 5) - p_big(w2))
        score = (R['site_cap'].get(site) or 0) * pv(age_h) * big
        score56 = (R['site_cap'].get(site) or 0) * pv(age_h) * s5
        wm = (w1 + w2) / 2 if w1 and w2 else (w1 or w2)
        sites.append({'id': site, 'name': R['site_name'].get(site), 'co': R['site_org'].get(site), 'po': po, 'cap': R['site_cap'].get(site) or 0,
                      'stocked': weeks[j].isoformat(), 'age': round(age, 1), 'g2': round(w2 * GUT, 2) if w2 else None,
                      'pace': round(f, 2), 'p_harvest': round(pv(age_h), 3), 'note': SITES_LARGE.get(site, ''), 'disease': sorted(mal),
                      'dd_vs_zone': round(ddg), 'temp_weeks': nwt,
                      'q56': part_t(wm, 5, 6), 'q6': part_t(wm, 6), 'p6': round(big, 3), 'p56': round(s5, 3), 'score': score, 'score56': score56})
    zones = []
    for po in sorted({x['po'] for x in sites}):
        L = [x for x in sites if x['po'] == po]
        tot, tot56 = sum(x['score'] for x in L), sum(x['score56'] for x in L)
        if not tot and not tot56: continue
        cos = collections.defaultdict(lambda: {'s6': 0.0, 's56': 0.0, 'sites': 0, 'cap': 0, 'pace': 1.0})
        for x in L:
            if x['score'] + x['score56'] <= 0: continue
            c = cos[x['co']]; c['s6'] += x['score']; c['s56'] += x['score56']; c['sites'] += 1; c['cap'] += x['cap']; c['pace'] = x['pace']
        zones.append({'po': po, 'score6': round(tot), 'score56': round(tot56),
                      'companies': sorted([{'co': k, 'share6': round(100 * v['s6'] / tot, 1) if tot else 0, 'share56': round(100 * v['s56'] / tot56, 1) if tot56 else 0,
                                            'sites': v['sites'], 'cap': v['cap'], 'pace': v['pace']} for k, v in cos.items()], key=lambda c: -c['share6'] - c['share56'] / 2)[:12],
                      'cycle_months': round(zone_med.get(po, 0), 1),
                      'sites': sorted([{k: v for k, v in x.items() if k not in ('score', 'score56', 'po')} for x in L if x['score'] + x['score56'] > 0],
                                      key=lambda x: -(x['p_harvest'] * (x['p6'] + x['p56'] / 2)))[:15]})
    # ---- reservoir de gros poissons par eleveur : ce qui reste en mer, mois apres mois, et ce qui a ete vide depuis le registre ----
    # Biomasse de chaque site = biomasse reelle de sa zone a la fin du mois (registre), repartie entre les sites qui ont du poisson
    # selon capacite x poids estime (un site jeune pese peu). Part de 6 kg+ et de 5-6 kg du site : poids estime (age, rythme de
    # l'eleveur, temperature), repartition log-normale. Apres le dernier registre, les sites vides depuis (statut BarentsWatch de la
    # semaine) sortent du reservoir, ceux qui restent grossissent ; la biomasse des zones reste celle du dernier registre.
    def bio_zone(ym):
        b = collections.defaultdict(float)
        for c in C:
            if c['year'] * 100 + c['month'] == ym and c['po'] and c['stock'] and c['weight_kg']: b[c['po']] += c['stock'] * c['weight_kg'] / 1000
        return b
    def idx_fin(ym):
        y_, m_ = divmod(ym, 100); f_ = dt.date(y_ + (m_ == 12), m_ % 12 + 1, 1) - dt.timedelta(days=1)
        L_ = [i for i, w in enumerate(weeks) if w <= f_]; return L_[-1] if L_ else None
    def reservoir(i, ym_bio):
        BZ = bio_zone(ym_bio); raw = []
        for site, s_ in st['sites'].items():
            po = R['site_po'].get(site)
            if not po or not commercial(site) or i >= len(s_): continue
            j = debut(s_, i)
            if j is None: continue
            co = R['site_org'].get(site); f = rythme.get((po, co), 1.0)
            age = (weeks[i] - weeks[j]).days / 30.44 + DECALAGE.get(site, 0.0)
            w = poids(po, age * f)
            if not w: continue
            w, _, _ = ajuste_temp(site, po, j, w)
            raw.append((site, po, co, (R['site_cap'].get(site) or 0) * min(1.0, w / 5.5), w))
        tz = collections.defaultdict(float)
        for x in raw: tz[x[1]] += x[3]
        out_ = {}
        for site, po, co, wt, w in raw:
            b_ = BZ.get(po, 0) * wt / tz[po] if tz[po] else 0
            out_[site] = (co, po, b_, b_ * part_t(w, 6), b_ * part_t(w, 5, 6))
        return out_
    res_hist = {}
    try:
        mois_bio = sorted({c['year'] * 100 + c['month'] for c in C})
        for ym in mois_bio[-4:]:
            i_ = idx_fin(ym)
            if i_ is not None: res_hist[ym] = reservoir(i_, ym)
        res_now = reservoir(last, mois_bio[-1])
    except Exception as ex:  # noqa: BLE001  (le reste du fichier ne doit pas tomber pour ce tableau)
        print('reservoir :', ex); res_hist, res_now = {}, {}
    reservoir_eleveurs = []
    if res_hist and res_now:
        dern_b = max(res_hist); R0 = res_hist[dern_b]
        agg = lambda D, co, k: sum(v[k] for v in D.values() if v[0] == co)
        cos_ = sorted({v[0] for v in R0.values()} | {v[0] for v in res_now.values()}, key=lambda co: -agg(R0, co, 3))
        for co in cos_[:25]:
            vide_ = [s_ for s_, v in R0.items() if v[0] == co and s_ not in res_now]
            reservoir_eleveurs.append({'co': co,
                'hist6': {str(ym): round(agg(D, co, 3)) for ym, D in sorted(res_hist.items())},
                'hist56': {str(ym): round(agg(D, co, 4)) for ym, D in sorted(res_hist.items())},
                'now6': round(agg(res_now, co, 3)), 'now56': round(agg(res_now, co, 4)), 'now_bio': round(agg(res_now, co, 2)),
                'emptied_sites': len(vide_), 'emptied6': round(sum(R0[s_][3] for s_ in vide_)), 'emptied56': round(sum(R0[s_][4] for s_ in vide_)),
                'emptied_bio': round(sum(R0[s_][2] for s_ in vide_)),
                'sites_now': sum(1 for v in res_now.values() if v[0] == co)})
    # ---- durees de cycle par eleveur et par zone (cycles termines depuis 2023) ----
    maladie = collections.defaultdict(list)                     # site -> [(debut aaaass, fin aaaass, maladie)]
    for x in (d.get('bw_weekly') or {}).get('site_dis', []):
        maladie[str(x[0])].append((x[3], x[4], x[2]))
    tous = []
    yw = lambda k: weeks[k].isocalendar()[0] * 100 + weeks[k].isocalendar()[1]
    det = collections.defaultdict(lambda: {'len': [], 'len_ok': [], 'len_dis': [], 'fallow': [], 'by_year': collections.defaultdict(list), 'disease': 0, 'ends': []})
    for site, s in st['sites'].items():
        po = R['site_po'].get(site); co = R['site_org'].get(site)
        if not po or not commercial(site): continue
        k = 1
        while k <= last:
            if s[k] in 'f-' and s[k - 1] == 'a' and s[k:k + 3].count('a') == 0:
                j = debut(s, k - 1)
                if j is not None and weeks[k] >= dt.date(2023, 1, 1) and (weeks[k] - weeks[j]).days > 120:
                    m = (weeks[k] - weeks[j]).days / 30.44
                    types = sorted({t for a, b, t in maladie.get(site, []) if a <= yw(k) and b >= yw(j)})
                    tous.append({'po': po, 'co': co, 'len': m, 'dis': types, 'end': weeks[k]})
                    for key in ((po, co), (0, co), (po, '*')):
                        x = det[key]; x['len'].append(m); x['by_year'][weeks[k].year].append(m); x['ends'].append((weeks[k], m))
                        (x['len_dis'] if types else x['len_ok']).append(m)
                        if types: x['disease'] += 1
                    # jachere qui suit : semaines jusqu'a la prochaine mise en mer
                    e = k
                    while e <= last and s[e] != 'a': e += 1
                    if e <= last:
                        for key in ((po, co), (0, co), (po, '*')): det[key]['fallow'].append(e - k)
            k += 1
    def q(L, p):
        L = sorted(L); i = (len(L) - 1) * p; a = int(i); b = min(a + 1, len(L) - 1)
        return L[a] + (L[b] - L[a]) * (i - a)
    actifs = collections.defaultdict(list)
    for x in sites: actifs[(x['po'], x['co'])].append(x['age']); actifs[(0, x['co'])].append(x['age'])
    # duree attendue d'un cycle (mediane de l'eleveur dans la zone, sinon de la zone) : sites a moins de ~2 mois de leur vidage theorique
    def attendu(po, co):
        L = det[(po, co)]['len'] if len(det.get((po, co), {}).get('len', [])) >= 3 else det.get((po, '*'), {}).get('len', [])
        return statistics.median(L) if L else None
    proches = collections.defaultdict(int)
    for x in sites:
        e = attendu(x['po'], x['co'])
        if e is not None and e - 2.5 <= x['age'] <= e:
            for key in ((x['po'], x['co']), (0, x['co']), (x['po'], '*'), (0, '*')): proches[key] += 1
    # tendance : mediane glissante sur 12 mois des cycles termines, calculee il y a 9, 6, 3 mois et aujourd'hui
    # (12 mois pour gommer la saison). "Acceleration" = baisse a chaque pas et d'au moins 0,4 mois au total.
    def tendance(ends):
        T = []
        for i in (9, 6, 3, 0):
            b = now - dt.timedelta(days=30.44 * i); a = b - dt.timedelta(days=365)
            L = [m for e, m in ends if a < e <= b]
            T.append(round(statistics.median(L), 1) if len(L) >= 5 else None)
        acc = None not in T and T[0] > T[1] > T[2] > T[3] and T[0] - T[3] >= 0.4
        return T, acc
    cyc = []
    for (po, co), x in det.items():
        if co == '*' or len(x['len']) < 3: continue
        zmed = det[(po, '*')]['len'] if po else [m for (p2, c2), y in det.items() if c2 == '*' for m in y['len']]
        cyc.append({'po': po, 'co': co, 'cycles': len(x['len']), 'median': round(statistics.median(x['len']), 1),
                    'p25': round(q(x['len'], .25), 1), 'p75': round(q(x['len'], .75), 1),
                    'pace': round(statistics.median(zmed) / statistics.median(x['len']), 2) if zmed else None,
                    'fallow_weeks': round(statistics.median(x['fallow'])) if x['fallow'] else None,
                    'by_year': {str(a): round(statistics.median(L), 1) for a, L in sorted(x['by_year'].items()) if len(L) >= 2},
                    'disease_share': round(100 * x['disease'] / len(x['len'])),
                    'median_ok': round(statistics.median(x['len_ok']), 1) if len(x['len_ok']) >= 3 else None,
                    'median_dis': round(statistics.median(x['len_dis']), 1) if len(x['len_dis']) >= 3 else None,
                    'active_sites': len(actifs.get((po, co), [])), 'active_age': round(statistics.median(actifs[(po, co)]), 1) if actifs.get((po, co)) else None,
                    'due_2m': proches.get((po, co), 0), 'trend': tendance(x['ends'])[0], 'accel': tendance(x['ends'])[1]})
    # rythme national d'un eleveur : moyenne de ses rythmes de zone ponderee par ses cycles (les zones du nord ont des cycles plus longs :
    # comparer a la mediane nationale penaliserait les eleveurs du nord)
    for c in cyc:
        if c['po'] == 0:
            Z = [(z['pace'], z['cycles']) for z in cyc if z['co'] == c['co'] and z['po'] and z['pace']]
            c['pace'] = round(sum(p * n for p, n in Z) / sum(n for _, n in Z), 2) if Z else None
    # impact des maladies : ecart de duree de chaque cycle touche a la mediane des cycles sains de sa zone
    sain = {po: statistics.median(det[(po, '*')]['len_ok']) for (po, co) in det if co == '*' and len(det[(po, '*')]['len_ok']) >= 5}
    impact = []
    for t in sorted({t for c in tous for t in c['dis']}):
        L = [c for c in tous if t in c['dis'] and c['po'] in sain]
        if len(L) < 3: continue
        ec = [c['len'] - sain[c['po']] for c in L]
        impact.append({'disease': t, 'cycles': len(L), 'median': round(statistics.median([c['len'] for c in L]), 1),
                       'vs_healthy': round(statistics.median(ec), 1), 'shorter_share': round(100 * sum(1 for e in ec if e < -1) / len(ec)),
                       'zones': [[po, k] for po, k in collections.Counter(c['po'] for c in L).most_common()]})
    tous_sains = [c for c in tous if not c['dis']]
    # poids moyen abattu par zone (vide), 12 derniers mois et 12 mois d'avant, depuis le registre de la biomasse
    mois = sorted({c['year'] * 100 + c['month'] for c in C})
    der = mois[-12:]; avant = mois[-24:-12]
    def pm(po, M):
        h = sum(c['harv_stk'] or 0 for c in C if c['po'] == po and c['year'] * 100 + c['month'] in M)
        k = sum(c['harv_kg'] or 0 for c in C if c['po'] == po and c['year'] * 100 + c['month'] in M)
        return (round(k / h * GUT, 2) if h else None), round(k * GUT / 1e6, 1)
    poids_zone = {}
    for po in sorted({c['po'] for c in C if c['po']}):
        (w, v), (wp, vp) = pm(po, set(der)), pm(po, set(avant))
        poids_zone[po] = {'harvest_kg': w, 'harvest_kg_prev': wp, 'harvest_kt': v, 'harvest_kt_prev': vp}
    zones_cyc = [{'po': po, 'cycles': len(x['len']), 'median': round(statistics.median(x['len']), 1),
                  'median_ok': round(statistics.median(x['len_ok']), 1) if len(x['len_ok']) >= 3 else None,
                  'median_dis': round(statistics.median(x['len_dis']), 1) if len(x['len_dis']) >= 3 else None,
                  'disease_share': round(100 * x['disease'] / len(x['len'])), 'active_sites': sum(1 for y in sites if y['po'] == po),
                  'due_2m': proches.get((po, '*'), 0), 'trend': tendance(x['ends'])[0], 'accel': tendance(x['ends'])[1],
                  'active_age': round(statistics.median([y['age'] for y in sites if y['po'] == po]), 1) if any(y['po'] == po for y in sites) else None,
                  **poids_zone.get(po, {}),
                  'fallow_weeks': round(statistics.median(x['fallow'])) if x['fallow'] else None,
                  'by_year': {str(a): round(statistics.median(L), 1) for a, L in sorted(x['by_year'].items()) if len(L) >= 3}}
                 for (po, co), x in det.items() if co == '*']
    # ---- classement des eleveurs : tonnes de 5-6 kg et 6 kg+ attendues sur les deux mois qui suivent le registre ----
    mois_r = sorted({c['year'] * 100 + c['month'] for c in C}); dern = mois_r[-1]
    nxt = lambda k: k + 1 if k % 100 < 12 else (k // 100 + 1) * 100 + 1
    cibles = [nxt(dern), nxt(nxt(dern))]
    def recolte(ym, ratio=None, vol=None):
        z = collections.defaultdict(lambda: [0.0, 0.0, 0.0])
        for c in C:
            if c['year'] * 100 + c['month'] != ym or not c['po'] or not c['harv_stk'] or not c['harv_kg']: continue
            w = c['harv_kg'] / c['harv_stk'] * ((ratio or {}).get(c['po'], 1.0)); t = c['harv_stk'] * w * GUT / 1000 * ((vol or {}).get(c['po'], 1.0))
            x = z[c['po']]; x[0] += t; x[1] += t * part_t(w, 5, 6); x[2] += t * part_t(w, 6)
        return z
    def ytd(y):
        h, k = collections.defaultdict(float), collections.defaultdict(float)
        for c in C:
            if c['year'] == y and c['month'] <= dern % 100 and c['harv_stk']: h[c['po']] += c['harv_stk']; k[c['po']] += c['harv_kg']
        return {po: k[po] / h[po] for po in h if h[po]}
    def bio(ym):
        b = collections.defaultdict(float)
        for c in C:
            if c['year'] * 100 + c['month'] == ym and c['stock'] and c['weight_kg']: b[c['po']] += c['stock'] * c['weight_kg']
        return b
    y1, y0 = ytd(dern // 100), ytd(dern // 100 - 1); ratio = {po: y1[po] / y0[po] for po in y1 if y0.get(po)}
    b1, b0 = bio(dern), bio(dern - 100); vol = {po: b1[po] / b0[po] for po in b1 if b0.get(po)}
    def parts(z, po=None):
        v = [sum(x[i] for p_, x in z.items() if po is None or p_ == po) for i in range(3)]
        return (100 * v[1] / v[0], 100 * v[2] / v[0]) if v[0] > 0 else None
    def methode_G(o, t, po=None):
        # moitie : le dernier mois publie tel quel ; moitie : le dernier mois + la variation saisonniere de l'an dernier (meme ecart de mois)
        L, LT, LO = parts(recolte(o), po), parts(recolte(t - 100), po), parts(recolte(o - 100), po)
        if L is None: return LT
        if LT is None or LO is None: return L
        return tuple(min(95.0, max(0.0, L[i] + (LT[i] - LO[i]) / 2)) for i in range(2))
    # ---- estimation hebdomadaire entre deux registres (passages de bateaux de recolte x poids estime du site) ----
    # Chaque passage d'un bateau d'abattage, ou d'un wellboat hors semaine de traitement anti-poux, sur un site d'au moins 10 mois en
    # mer = une recolte ; poids du site selon son temps en mer (courbe des poids abattus de la zone), recale par le rapport
    # « poids reellement abattu / poids estime » de la zone sur les 3 derniers mois publies (suit le nouveau rythme de croissance).
    # Moitie-moitie avec la methode G pour la part de 6 kg+. Le registre sort vers le 20 du mois suivant : a la fin du mois vise, on
    # dispose du registre du mois d'avant. Test dans ces conditions (zones de plus de 1 500 t) : 2026, toutes zones 6,1 points d'erreur
    # moyenne contre 6,8 (zones 9-10 : 6,9 contre 8,6) ; 2024-2025 : 5,2 contre 5,5.
    WBH = os.path.join(ROOT, 'data', 'wellboats_hist.json'); TRF = os.path.join(ROOT, 'data', 'bw_treatments.json')
    nowcast_ev = collections.defaultdict(list)
    if os.path.exists(WBH) and os.path.exists(TRF) and not ASOF:
        hb = json.load(io.open(WBH, encoding='utf-8')); TRT = json.load(io.open(TRF, encoding='utf-8')).get('site_week', {})
        rows_ = [r for L in (hb.get('years') or {}).values() for r in L] + ((hb.get('current') or {}).get('rows') or [])
        wi_ = {(w.isocalendar()[0], w.isocalendar()[1]): i for i, w in enumerate(weeks)}
        for site, yy, ww, mm, typ, ts, hrs in rows_:
            site = str(site); po = R['site_po'].get(site)
            if not po or not ts or not commercial(site): continue
            if typ != 'S' and any(f'{site}|{yy}|{ww + d}' in TRT for d in (-1, 0, 1)): continue
            i = wi_.get((yy, ww)); s_ = st['sites'].get(site, '')
            if i is None or i >= len(s_): continue
            j = debut(s_, i)
            if j is None: continue
            age = ((weeks[i] - weeks[j]).days / 30.44 + DECALAGE.get(site, 0.0)) * rythme.get((po, R['site_org'].get(site)), 1.0)
            if age < 10: continue
            w_ = poids(po, age)
            if w_: nowcast_ev[(int(ts[:4]) * 100 + int(ts[5:7]), po)].append(w_)
    def poids_reel(ym, po):
        h = sum(c['harv_stk'] or 0 for c in C if c['po'] == po and c['year'] * 100 + c['month'] == ym)
        k = sum(c['harv_kg'] or 0 for c in C if c['po'] == po and c['year'] * 100 + c['month'] == ym)
        return k / h if h else None
    def recale(po):
        num = den = 0.0; o = dern
        for _ in range(3):
            a, L = poids_reel(o, po), nowcast_ev.get((o, po), [])
            if a and len(L) >= 3: num += a; den += sum(L) / len(L)
            o = o - 1 if o % 100 > 1 else (o // 100 - 1) * 100 + 12
        return num / den if den else 1.0
    def nowcast6(ym, po):
        L = nowcast_ev.get((ym, po), [])
        if len(L) < 3: return None, len(L)
        r = recale(po)
        return 100 * sum(part_t(w_ * r, 6) for w_ in L) / len(L), len(L)
    nowcast_out = {}
    prev = {}
    for ym in cibles:
        ly = recolte(ym - 100)
        V = {po: v[0] * vol.get(po, 1.0) for po, v in ly.items()}                # volume de la zone : l'an dernier x biomasse en mer
        Z = {po: methode_G(dern, ym, po) for po in V}
        Z = {po: z for po, z in Z.items() if z}
        N = methode_G(dern, ym)                                                  # part nationale (la mieux testee)
        nc = {po: nowcast6(ym, po) for po in Z}
        nowcast_out[ym] = {str(po): {'visits': n, 'share6_visits': round(v, 1) if v is not None else None, 'share6_G': round(Z[po][1], 1)} for po, (v, n) in nc.items()}
        if any(v is not None for v, n in nc.values()):
            Zb = {po: (z[0], (z[1] + nc[po][0]) / 2 if nc[po][0] is not None else z[1]) for po, z in Z.items()}
            tvz = sum(V[po] for po in Z)
            nat_g, nat_b = (sum(V[po] * Z[po][1] for po in Z) / tvz, sum(V[po] * Zb[po][1] for po in Z) / tvz) if tvz else (0, 0)
            N = (N[0], max(0.0, min(95.0, N[1] + nat_b - nat_g)))              # la part nationale suit l'ecart apporte par les passages
            Z = Zb
            for po in Z: nowcast_out[ym][str(po)]['share6_blend'] = round(Z[po][1], 1)
        tv = sum(V[po] for po in Z)
        k = [N[i] * tv / sum(V[po] * Z[po][i] for po in Z) if sum(V[po] * Z[po][i] for po in Z) else 1 for i in range(2)]
        prev[ym] = {po: [V[po], V[po] * min(95, Z[po][0] * k[0]) / 100, V[po] * min(95, Z[po][1] * k[1]) / 100] for po in Z}
    # ---- test des methodes de calibres sur les 24 derniers mois (1 et 2 mois d'avance) ----
    def wr(o):
        ms = [o // 100 * 100 + m for m in range(1, o % 100 + 1)]
        h = collections.defaultdict(float); kk = collections.defaultdict(float); h0 = collections.defaultdict(float); k0 = collections.defaultdict(float)
        for c in C:
            ym = c['year'] * 100 + c['month']
            if not c['po'] or not c['harv_stk']: continue
            if ym in ms: h[c['po']] += c['harv_stk']; kk[c['po']] += c['harv_kg']
            if ym + 100 in ms: h0[c['po']] += c['harv_stk']; k0[c['po']] += c['harv_kg']
        return {po: (kk[po] / h[po]) / (k0[po] / h0[po]) for po in h if h0.get(po) and h[po] and k0[po]}
    bt = {m: {'nat6': [], 'nat56': [], 'z6': [], 'z56': []} for m in ('A', 'D', 'G')}
    for o in [m for m in mois_r if m >= mois_r[-1] - 200 and nxt(nxt(m)) <= dern][-24:]:
        rat = wr(o)
        for t in (nxt(o), nxt(nxt(o))):
            act = recolte(t)
            if not parts(act): continue
            for m in ('A', 'D', 'G'):
                f = (lambda po=None: parts(recolte(t - 100, rat), po)) if m == 'A' else (lambda po=None: parts(recolte(o), po)) if m == 'D' else (lambda po=None: methode_G(o, t, po))
                p_, a_ = f(), parts(act)
                if p_: bt[m]['nat56'].append(p_[0] - a_[0]); bt[m]['nat6'].append(p_[1] - a_[1])
                for po in act:
                    if act[po][0] < 2000: continue
                    pz, az = f(po), parts(act, po)
                    if pz and az: bt[m]['z56'].append(pz[0] - az[0]); bt[m]['z6'].append(pz[1] - az[1])
    # ---- controle par zone des deux derniers mois publies : part de 6 kg+ prevue un mois avant (methode G) contre le registre.
    # C'est le seul controle reel : le registre donne tonnes et poids par zone, jamais par eleveur.
    prv = lambda k: k - 1 if k % 100 > 1 else (k // 100 - 1) * 100 + 12
    zone_checks = []
    for t in (prv(dern), dern):
        o, act = prv(t), recolte(t)
        rows_z = []
        for po in sorted(act):
            if act[po][0] < 1500: continue
            fz, az, lz = methode_G(o, t, po), parts(act, po), parts(recolte(t - 100), po)
            if fz and az:
                rows_z.append({'po': po, 'harvest_t': round(act[po][0]), 'forecast_share6': round(fz[1], 1), 'actual_share6': round(az[1], 1),
                               'forecast_share56': round(fz[0], 1), 'actual_share56': round(az[0], 1), 'ly_share6': round(lz[1], 1) if lz else None})
        fn, an = methode_G(o, t), parts(act)
        if rows_z and fn and an:
            zone_checks.append({'month': t, 'made_from': o, 'zones': rows_z, 'norway': {'forecast_share6': round(fn[1], 1), 'actual_share6': round(an[1], 1)},
                                'mean_gap_pts': round(sum(abs(r['forecast_share6'] - r['actual_share6']) for r in rows_z) / len(rows_z), 1),
                                'mean_gap_last_year_rule_pts': round(sum(abs(r['ly_share6'] - r['actual_share6']) for r in rows_z if r['ly_share6'] is not None) / max(1, sum(1 for r in rows_z if r['ly_share6'] is not None)), 1)})
    mae = lambda L: round(sum(abs(x) for x in L) / len(L), 1) if L else None
    test_calibres = {m: {k2: mae(v) for k2, v in r.items()} | {'bias6': round(sum(r['nat6']) / len(r['nat6']), 1) if r['nat6'] else None} for m, r in bt.items()}
    zt = collections.defaultdict(lambda: [0.0, 0.0, 0.0])
    for ym in cibles:
        for po, v in prev[ym].items():
            for i in range(3): zt[po][i] += v[i]
    ori = [i for i in range(last - 9 - 4 * 25, last - 9 + 1, 4) if i > 0]
    sp_tot, sa_tot = collections.defaultdict(float), collections.defaultdict(float)
    err_m, err_n, top_m, top_n, nz = [], [], 0, 0, 0
    for i in ori:
        P, A, Nn = collections.defaultdict(float), collections.defaultdict(float), collections.defaultdict(float)
        for site, s_ in st['sites'].items():
            po = R['site_po'].get(site)
            if not po or not commercial(site): continue
            j = debut(s_, i)
            if j is None: continue
            co = R['site_org'].get(site); cap = R['site_cap'].get(site) or 0
            age = ((weeks[i] - weeks[j]).days / 30.44 + DECALAGE.get(site, 0.0)) * rythme.get((po, co), 1.0)
            P[(po, co)] += cap * pv(age); Nn[(po, co)] += cap
            if vide(s_, i, 9): A[(po, co)] += cap
        for po in {k[0] for k in P}:
            ks = [k for k in set(P) | set(A) if k[0] == po]
            tp, ta, tn = sum(P[k] for k in ks), sum(A[k] for k in ks), sum(Nn[k] for k in ks)
            if ta < 3000 or not tp: continue
            nz += 1
            for k in ks:
                sp_tot[k[1]] += P[k] / tp * ta; sa_tot[k[1]] += A[k]
                a_, p_, n_ = 100 * A[k] / ta, 100 * P[k] / tp, 100 * Nn[k] / tn
                if a_ >= 5 or p_ >= 5: err_m.append(abs(p_ - a_)); err_n.append(abs(n_ - a_))
            best = max(ks, key=lambda k: A[k]); top_m += max(ks, key=lambda k: P[k]) == best; top_n += max(ks, key=lambda k: Nn[k]) == best
    # correction : capacite vraiment videe / capacite prevue, sur 2 ans, bornee entre 0,6 et 1,6 (au moins 20 000 t prevues au total)
    corr = {co: max(0.6, min(1.6, sa_tot[co] / v)) for co, v in sp_tot.items() if v >= 20000}
    test_eleveurs = {'origins': len(ori), 'zone_months': nz, 'mae_model': round(statistics.mean(err_m), 1) if err_m else None,
                     'mae_capacity': round(statistics.mean(err_n), 1) if err_n else None,
                     'top_model': round(100 * top_m / nz) if nz else None, 'top_capacity': round(100 * top_n / nz) if nz else None,
                     'corrections': {co: round(v, 2) for co, v in sorted(corr.items(), key=lambda kv: -sp_tot[kv[0]])[:15]}}
    fermes = collections.defaultdict(lambda: {'t': 0.0, 't56': 0.0, 't6': 0.0, 'zones': collections.defaultdict(lambda: {'t': 0.0, 't56': 0.0, 't6': 0.0, 'sites': 0, 'pd': 0, 'ila': 0}), 'pd': 0, 'ila': 0, 'sites': 0})
    for po, (T, T56, T6) in zt.items():
        L = [x for x in sites if x['po'] == po and x['p_harvest'] > 0]
        cf = lambda x: corr.get(x['co'], 1.0)
        wt = sum(x['cap'] * x['p_harvest'] * cf(x) for x in L); w56 = sum(x['cap'] * x['p_harvest'] * cf(x) * x['q56'] for x in L); w6 = sum(x['cap'] * x['p_harvest'] * cf(x) * x['q6'] for x in L)
        if not wt: continue
        # recolte de chaque site = part de la recolte de la zone ; dans cette recolte, part de 5-6 et 6+ selon le poids estime du site,
        # recalee pour que la zone retrouve son total (k), et plafonnee : un site ne peut pas recolter plus de gros que de poissons
        k56 = (T56 / T) / (w56 / wt) if w56 else 0; k6 = (T6 / T) / (w6 / wt) if w6 else 0
        for x in L:
            a = x['cap'] * x['p_harvest'] * cf(x); h = T * a / wt
            f56, f6 = x['q56'] * k56, x['q6'] * k6
            if f56 + f6 > 0.97: r = 0.97 / (f56 + f6); f56, f6 = f56 * r, f6 * r
            parts = (h, h * f56, h * f6)
            F = fermes[x['co']]; Zf = F['zones'][po]
            for k, v in zip(('t', 't56', 't6'), parts): F[k] += v; Zf[k] += v
            if parts[0] >= 50:
                F['sites'] += 1; Zf['sites'] += 1
                if 'PD' in x['disease']: F['pd'] += 1; Zf['pd'] += 1
                if 'ILA' in x['disease']: F['ila'] += 1; Zf['ila'] += 1
    # ---- bilan par eleveur : prevision archivee contre « constate » quand le registre des mois prevus est publie ----
    # Constate = la recolte reelle de chaque zone ce mois-la (registre : tonnes et calibres), repartie entre les eleveurs selon la capacite
    # des sites qu'ils ont reellement vides ce mois-la (statut hebdomadaire BarentsWatch). La taille des poissons par eleveur n'est publiee
    # nulle part : dans une zone, chaque eleveur recoit le calibre reel de la zone. Ce n'est donc PAS une mesure de l'eleveur (Nordlaks ne tient
    # que 23 % de la capacite de la zone 9) : ce bilan n'est plus publie, il ne sert qu'en interne ; l'ecart de rythme d'un eleveur se lit donc surtout dans le choix des zones et des mois.
    def constate(mois_cibles):
        res = collections.defaultdict(lambda: [0.0, 0.0, 0.0])
        for ym in mois_cibles:
            A_ = recolte(ym)
            vid = collections.defaultdict(float)                     # (po, eleveur) -> capacite videe dans le mois
            for site, s_ in st_tout.items():
                po = R['site_po'].get(site)
                if not po or not commercial(site): continue
                co = R['site_org'].get(site); cap = R['site_cap'].get(site) or 0
                for i, w in enumerate(weeks_tout):
                    if w.year * 100 + w.month != ym or i >= len(s_) or s_[i] != 'a': continue
                    if vide(s_, i, 3): vid[(po, co)] += cap; break
            totz = collections.defaultdict(float)
            for (po, co), c_ in vid.items(): totz[po] += c_
            for (po, co), c_ in vid.items():
                z = A_.get(po)
                if not z or not totz[po]: continue
                f_ = c_ / totz[po]
                for k2 in range(3): res[co][k2] += z[k2] * f_
        return res
    bilan = []
    ARCH = os.path.join(ROOT, 'data', 'big_fish_archive.json')
    arch_lu = json.load(io.open(ARCH, encoding='utf-8')) if os.path.exists(ARCH) else {}
    for orig, a in sorted(arch_lu.items()):
        ms = sorted({x['month'] for x in a['norway']})
        if not ms or any(m not in mois_r for m in ms): continue
        obs = constate(ms)
        for f in a.get('top', []):
            o_ = obs.get(f['co'])
            if not o_ or o_[0] < 300 or not f.get('harvest_t'): continue
            t6m, t56m = f.get('t6_model', f['t6']), f.get('t56_model', f['t56'])   # la prevision du modele, avant correction
            bilan.append({'made_from': int(orig), 'months': ms, 'co': f['co'],
                          'shown_share6': round(100 * f['t6'] / f['harvest_t'], 1),
                          'forecast_share6': round(100 * t6m / f['harvest_t'], 1), 'actual_share6': round(100 * o_[2] / o_[0], 1),
                          'forecast_share56': round(100 * t56m / f['harvest_t'], 1), 'actual_share56': round(100 * o_[1] / o_[0], 1),
                          'forecast_harvest_t': f['harvest_t'], 'actual_harvest_t': round(o_[0])})
    # correction par eleveur apprise sur les bilans deja publies : TESTEE ET NON RETENUE (FAC_ELEVEUR = 0).
    # Previsions refaites comme a l'epoque, origines juil. 2025 - aout 2026 (236 cas eleveur x fenetre) : erreur moyenne sur la part de
    # 6 kg+ 5,58 points sans correction, 5,72 a 5,89 avec (ecart moyen x 0,5 a 1, toutes fenetres ou les 3 a 6 dernieres), et pas mieux en
    # relatif au national. L'ecart d'un eleveur change de signe avec la saison (Nordlaks : +4 a +11 points chaque fenetre d'aout 2025 a
    # fevrier 2026, -6 a -31 de mars a aout 2026) : c'est le calendrier national qui decale, pas un biais propre a l'eleveur.
    # A rouvrir quand deux saisons de bilans permettront une correction par eleveur ET par saison.
    FAC_ELEVEUR = 0.0
    corr = {}
    _b = collections.defaultdict(list)
    for x in bilan: _b[x['co']].append(x)
    for co, L in _b.items():
        if len(L) < 2: continue
        d6 = statistics.mean(x['actual_share6'] - x['forecast_share6'] for x in L)
        d56 = statistics.mean(x['actual_share56'] - x['forecast_share56'] for x in L)
        if FAC_ELEVEUR: corr[co] = (max(-8, min(8, FAC_ELEVEUR * d56)), max(-8, min(8, FAC_ELEVEUR * d6)), len(L))
    classement = sorted([{'co': co, 'harvest_t': round(F['t']), 't56': round(F['t56']), 't6': round(F['t6']),
                          'share56': round(100 * F['t56'] / F['t'], 1) if F['t'] else 0, 'share6': round(100 * F['t6'] / F['t'], 1) if F['t'] else 0,
                          'sites': F['sites'], 'pd_sites': F['pd'], 'ila_sites': F['ila'], 'pace': next((c['pace'] for c in cyc if c['co'] == co and c['po'] == 0 and c['pace']), 1.0),
                          'zones': sorted([{'po': po, 'harvest_t': round(v['t']), 't56': round(v['t56']), 't6': round(v['t6']),
                                            'share56': round(100 * v['t56'] / v['t'], 1) if v['t'] else 0, 'share6': round(100 * v['t6'] / v['t'], 1) if v['t'] else 0,
                                            'sites': v['sites'], 'pd_sites': v['pd'], 'ila_sites': v['ila']} for po, v in F['zones'].items() if v['t'] >= 20],
                                          key=lambda z: -(z['t56'] + z['t6']))}
                         for co, F in fermes.items() if F['t56'] + F['t6'] >= 20], key=lambda c: -(c['t56'] + c['t6']))
    # correction par eleveur, puis renormalisation : le total national (calibre de la Norvege, teste a part) ne bouge pas,
    # seule la repartition des gros poissons entre eleveurs change
    for c in classement:
        c['t56_model'], c['t6_model'] = c['t56'], c['t6']
        k3 = corr.get(c['co'])
        if k3 and c['harvest_t']:
            c['correction56'], c['correction6'], c['checks'] = round(k3[0], 1), round(k3[1], 1), k3[2]
            c['t56'] = max(0, c['t56'] + c['harvest_t'] * k3[0] / 100); c['t6'] = max(0, c['t6'] + c['harvest_t'] * k3[1] / 100)
    for key in ('t56', 't6'):
        m0, m1 = sum(c[key + '_model'] for c in classement), sum(c[key] for c in classement)
        for c in classement:
            c[key] = round(c[key] * m0 / m1) if m1 else c[key]
            c['share' + key[1:]] = round(100 * c[key] / c['harvest_t'], 1) if c['harvest_t'] else 0
    classement.sort(key=lambda c: -(c['t56'] + c['t6']))
    def tots(z): return [sum(v[i] for v in z.values()) for i in range(3)]
    resume = []
    for ym in cibles:
        P, A = tots(prev[ym]), tots(recolte(ym - 100))
        resume.append({'month': ym, 'harvest_t': round(P[0]), 't56': round(P[1]), 't6': round(P[2]), 'share56': round(100 * P[1] / P[0], 1), 'share6': round(100 * P[2] / P[0], 1),
                       'ly_share56': round(100 * A[1] / A[0], 1), 'ly_share6': round(100 * A[2] / A[0], 1), 'ly_t56': round(A[1]), 'ly_t6': round(A[2]), 'ly_harvest_t': round(A[0])})
    Y = [tots(recolte(dern // 100 * 100 + m)) for m in range(1, dern % 100 + 1)]; S = [sum(x[i] for x in Y) for i in range(3)]
    d12 = set(mois_r[-12:])
    tout = sum(c['harv_kg'] or 0 for c in C if c['year'] * 100 + c['month'] in d12)
    zon = sum(c['harv_kg'] or 0 for c in C if c['po'] and c['year'] * 100 + c['month'] in d12)
    part_zones = round(zon / tout, 4) if tout else 1.0
    # archive des previsions et controle quand les mois prevus sont publies
    ARCH = os.path.join(ROOT, 'data', 'big_fish_archive.json')
    arch = json.load(io.open(ARCH, encoding='utf-8')) if os.path.exists(ARCH) else {}
    if ASOF:   # simulation : on ecrit seulement la prevision, ailleurs, sans toucher a l'archive ni au fichier du tableau de bord
        io.open(os.environ.get('BF_OUT') or '/dev/stdout', 'w', encoding='utf-8').write(json.dumps(
            {'register_month': dern, 'months': cibles, 'made': now.isoformat(), 'reconstructed': True, 'norway': resume,
             'top': [{'co': c['co'], 't56': c['t56'], 't6': c['t6'], 't56_model': c['t56_model'], 't6_model': c['t6_model'], 'harvest_t': c['harvest_t']} for c in classement[:30]]}, ensure_ascii=False))
        return
    arch.setdefault(str(dern), {'made': now.isoformat(), 'norway': resume,
                                'top': [{'co': c['co'], 't56': c['t56'], 't6': c['t6'], 't56_model': c['t56_model'], 't6_model': c['t6_model'], 'harvest_t': c['harvest_t']} for c in classement[:30]]})
    io.open(ARCH, 'w', encoding='utf-8').write(json.dumps(arch, ensure_ascii=False, separators=(',', ':')))
    controles = []
    for orig, a in sorted(arch.items()):
        for x in a['norway']:
            if x['month'] in mois_r:
                A = tots(recolte(x['month']))
                controles.append({'made_from': int(orig), 'month': x['month'], 'forecast_share56': x['share56'], 'forecast_share6': x['share6'],
                                  'actual_share56': round(100 * A[1] / A[0], 1), 'actual_share6': round(100 * A[2] / A[0], 1),
                                  'forecast_harvest_t': x['harvest_t'], 'actual_harvest_t': round(A[0])})
    ytd_share = {'share56': round(100 * S[1] / S[0], 1), 'share6': round(100 * S[2] / S[0], 1), 'from': dern // 100 * 100 + 1, 'to': dern}
    tot_all = sum(z['score6'] for z in zones) or 1
    for z in zones: z['zone_share6'] = round(100 * z['score6'] / tot_all, 1)
    zones.sort(key=lambda z: -z['score6'])
    out = {'meta': {'generated': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'week': now.isoformat(),
                    'active_sites': len(sites), 'offshore': [{'id': k, 'name': R['site_name'].get(k), 'what': v, 'po': R['site_po'].get(k),
                    'cap': R['site_cap'].get(k), 'status_last_12_weeks': st['sites'].get(k, '')[-12:]} for k, v in SITES_LARGE.items()], 'backtest': {str(b): round(100 * v, 1) for b, v in sorted(p_vide.items())},
                    'method': 'site age from fallow history (BarentsWatch) x zone growth curve (biomass register) x measured harvest chance by age'},
           'zones': zones,
           'ranking': {'months': cibles, 'register_month': dern, 'farmers': classement, 'norway': resume, 'ytd': ytd_share,
                       'zone_share': part_zones, 'gut': GUT, 'checks': controles, 'zone_checks': zone_checks, 'farmer_checks': [],
                       'farmer_checks_note': 'Removed: no size is published by farmer. The former "found" figure was the average size mix of the farmer\'s zones, not a measurement. See zone_checks.', 'reservoir': {'register_month': max(res_hist) if res_hist else None, 'week': now.isoformat(), 'farmers': reservoir_eleveurs}, 'test_sizes': test_calibres, 'nowcast': nowcast_out, 'test_farmers': test_eleveurs,
                       'method': 'size mix: half the last reported month, half the last month plus last year\'s seasonal change (tested best); '
                                 'shared between farmers by site capacity x harvest chance x size mix at the estimated weight; ILA and PD adjust timing and weight'},
           'cycles': {'since': '2023-01-01', 'min_cycles': 3, 'farmers': sorted(cyc, key=lambda c: (c['po'], -c['cycles'])),
                      'zones': sorted(zones_cyc, key=lambda z: z['po']), 'disease_impact': impact,
                      'norway': {'cycles': len(tous), 'median': round(statistics.median([c['len'] for c in tous]), 1) if tous else None,
                                 'median_ok': round(statistics.median([c['len'] for c in tous_sains]), 1) if tous_sains else None,
                                 'disease_share': round(100 * (len(tous) - len(tous_sains)) / len(tous)) if tous else None,
                                 'harvest_months': [der[0], der[-1]],
                                 'due_2m': proches.get((0, '*'), 0), 'active_sites': len(sites),
                                 'trend': tendance([(e, c['len']) for c in tous for e in [c['end']]])[0],
                                 'accel': tendance([(e, c['len']) for c in tous for e in [c['end']]])[1]}}}
    io.open(OUT, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    print(f"data/big_fish.json : {len(sites)} commercial sites with fish, week of {now}, {len(zones)} zones")


if __name__ == '__main__':
    main()
