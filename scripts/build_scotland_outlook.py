#!/usr/bin/env python3
"""
data/scotland_outlook.json : projection d'abattage par fermier en Ecosse, construite sur les fermes (pas sur les plans
annonces par les fermiers). Revue chaque mois avec le fichier de mortalite Salmon Scotland et les releves de poux.

Methode
  1. Chaque ferme qui a du poisson (data/scotland_cycles.json) sera videe apres la duree de cycle habituelle du fermier
     (cycles mis a l'eau et termines depuis 2021). Trois rythmes : rapide (quart des cycles les plus courts), central
     (mediane), lent (quart des plus longs). On ne garde que les durees plus longues que l'age actuel du cycle.
  2. Capacite videe (licence SEPA) -> tonnes : rapport tonnes abattues / capacite videe du fermier sur 2024-2025
     (recoltes publiees par les fermiers cotes, poids vide). Sans recolte publiee (Cooke) : rapport moyen des autres.
  3. Correction par la mortalite : survie de janvier a octobre de l'annee en cours contre la meme periode de l'an
     dernier (moyenne des fermes du fermier, rapport mensuel Salmon Scotland).
  4. Les mises a l'eau pas encore faites ne sont pas comptees : pour un fermier a cycles courts (Cooke, deux etapes),
     la projection a plus d'un an est un minimum.

Chaque mois, la projection est gardee dans data/scotland_outlook_hist.json pour montrer ce que la mise a jour change.
Le contexte ecrit a la main (decisions des fermiers, finances) est dans data/scotland_outlook_notes.json.

    python3 scripts/build_scotland_outlook.py
"""
import collections
import datetime as dt
import difflib
import re
import json
import os
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'data')
OUT = os.path.join(D, 'scotland_outlook.json')
HIST = os.path.join(D, 'scotland_outlook_hist.json')
NOTES = os.path.join(D, 'scotland_outlook_notes.json')
COS = ['Mowi', 'Scottish Sea Farms', 'Bakkafrost Scotland', 'Cooke', 'Loch Duart']
# recoltes publiees, tonnes videes (calendaires ; Loch Duart : exercice avril-mars rapporte a l'annee de debut)
REPORTED = {'Mowi': {'2024': 66000, '2025': 72000}, 'Scottish Sea Farms': {'2024': 40400, '2025': 32800},
            'Bakkafrost Scotland': {'2024': 27900, '2025': 23200}, 'Loch Duart': {'2023': 3893, '2024': 5620, '2025': 8142}}
CAL = ('2024', '2025')
CAL_C = {'Loch Duart': ('2023', '2024', '2025')}     # exercice decale : trois ans pour lisser


def main():
    C = json.load(open(os.path.join(D, 'scotland_cycles.json')))
    S, lw = C['sites'], dt.date.fromisoformat(C['meta']['last_week'])
    Y0 = lw.year
    yrs = [str(Y0 - 2), str(Y0 - 1), str(Y0), str(Y0 + 1), str(Y0 + 2)]
    # durees des cycles termines, non tronques
    dur = collections.defaultdict(list)
    for s, a, b, left, open_, wd, mo in C['cycles']:
        c = S[s]['co']
        if not left and not open_ and a <= (C['typical'].get(c) or {}).get('stocked_until', '0'):
            dur[c].append(mo)
    # capacite videe par annee (cycles termines)
    done = collections.defaultdict(lambda: collections.defaultdict(float))
    for s, a, b, left, open_, wd, mo in C['cycles']:
        if not open_:
            done[S[s]['co']][b[:4]] += S[s]['cap'] or 0
    # survie de chaque cycle ouvert depuis sa mise a l'eau, contre la moyenne des fermes du fermier sur les memes mois
    # (rapport mensuel Salmon Scotland, depuis janvier 2025 ; fermes rattachees aux sites des releves de poux par le nom)
    M = json.load(open(os.path.join(D, 'scotland_mortality.json')))
    ALIAS = {('Loch Duart', 'Oldany'): 'Clashnessie Bay', ('Loch Duart', 'Leanish'): 'Leinish'}
    norm = lambda x: set(re.sub(r'[^a-z ]', ' ', x.lower().replace('loch ', ' ').replace(' bay', ' ')).split())
    byco = collections.defaultdict(list)
    for no, x in S.items():
        byco[x['co']].append((no, x['name']))
    fmap = {}
    for k in M['months']:
        for f in M['months'][k]['farms']:
            key = (f['co'], f['farm'])
            if key in fmap:
                continue
            best = None
            for no, n in byco.get(f['co'], []):
                if ALIAS.get(key) and ALIAS[key].lower() in n.lower():
                    best = (2, no); break
                a, b = norm(f['farm']), norm(n)
                sc = max(len(a & b) / max(1, len(a)), difflib.SequenceMatcher(None, f['farm'].lower(), n.lower()).ratio())
                if best is None or sc > best[0]:
                    best = (sc, no)
            fmap[key] = best[1] if best and best[0] >= 0.6 else None
    mon = collections.defaultdict(dict); comean = collections.defaultdict(dict)
    for k, v in M['months'].items():
        g = collections.defaultdict(list)
        for f in v['farms']:
            if f['m'] is None:
                continue
            g[f['co']].append(f['m'])
            if fmap.get((f['co'], f['farm'])):
                mon[fmap[(f['co'], f['farm'])]][k] = f['m']
        for c_, vals in g.items():
            comean[c_][k] = st.mean(vals)
    sitef, sitesurv = {}, {}
    for s, a, b, left, open_, wd, mo in C['cycles']:
        if not open_ or s not in mon:
            continue
        k0 = a[:4] + a[5:7]; c = S[s]['co']; sv = sr = 1.0
        for k, m_ in mon[s].items():
            if k >= k0 and k in comean[c]:
                sv *= 1 - m_ / 100; sr *= 1 - comean[c][k] / 100
        sitef[s] = min(1.3, max(0.2, sv / sr)); sitesurv[s] = round(100 * (1 - sv), 1)
    # projection des cycles ouverts, trois rythmes
    pace = {}
    proj = {k: collections.defaultdict(lambda: collections.defaultdict(float)) for k in ('fast', 'central', 'slow')}
    half = collections.defaultdict(lambda: collections.defaultdict(float))       # central, par semestre
    cohort = collections.defaultdict(lambda: collections.defaultdict(float))     # central : annee de mise a l'eau -> annee de sortie
    age_now = collections.defaultdict(lambda: collections.Counter())
    for s, a, b, left, open_, wd, mo in C['cycles']:
        if not open_:
            continue
        c = S[s]['co']; Dc = sorted(dur.get(c) or [])
        if len(Dc) < 8:
            continue
        a0 = dt.date.fromisoformat(a); age = (lw - a0).days / 30.44; cap0 = S[s]['cap'] or 0; cap = cap0 * sitef.get(s, 1.0)
        cls = 'before 2021' if left else ('18 months +' if age >= 18 else '12–18 months' if age >= 12 else '6–12 months' if age >= 6 else 'under 6 months')
        age_now[c][cls] += cap0
        q = st.quantiles(Dc, n=4)
        # rythme rapide : cycles courts mais complets (12 mois et plus, sauf Cooke qui transfere ses poissons a mi-parcours) ;
        # les cycles plus courts sont surtout des fermes videes en urgence
        Dl = [d for d in Dc if d >= 12] if c != 'Cooke' else Dc
        qf = st.quantiles(Dl, n=4)[0] if len(Dl) >= 8 else q[0]
        pace[c] = {'q1': round(q[0], 1), 'median': round(q[1], 1), 'q3': round(q[2], 1), 'fast': round(qf, 1), 'n': len(Dc)}
        for k, rng in (('fast', (min(qf, q[1]), q[1])), ('central', (q[0], q[2])), ('slow', (q[1], 99))):
            # cycle deja plus long que tous ceux du fermier : vide dans les 6 mois
            pool = [d for d in Dc if rng[0] <= d <= rng[1] and d > age] or [d for d in Dc if d > age] or [age + i for i in (1, 2, 3, 4, 5, 6)]
            for d in pool:
                e = a0 + dt.timedelta(days=d * 30.44)
                e = max(e, lw)
                proj[k][c][str(e.year)] += cap / len(pool)
                if k == 'central':
                    half[c][f'{e.year}H{1 if e.month <= 6 else 2}'] += cap / len(pool)
                    cohort[c][(a[:4] if not left else 'before', str(e.year))] += cap / len(pool)
    # scenario « un seul ete en mer » : chaque poisson est abattu avant son deuxieme ete (fin juin de l'annee qui suit
    # son premier ete), pas avant 12 mois de mer ; abattage etale sur les 8 mois avant cette limite
    one = collections.defaultdict(lambda: collections.defaultdict(float))
    one_h = collections.defaultdict(lambda: collections.defaultdict(float))
    for s, a, b, left, open_, wd, mo in C['cycles']:
        if not open_:
            continue
        c = S[s]['co']; a0 = dt.date.fromisoformat(a); cap = (S[s]['cap'] or 0) * sitef.get(s, 1.0)
        first = a0.year if a0.month <= 6 else a0.year + 1
        dl = dt.date(first + 1, 6, 30)
        st0 = max(a0 + dt.timedelta(days=365), dl - dt.timedelta(days=240), lw)
        if left or st0 > dl:
            st0, dl = lw, max(lw + dt.timedelta(days=120), dl if not left else lw + dt.timedelta(days=120))
        ms = []
        d = dt.date(st0.year, st0.month, 15)
        while d <= dl:
            ms.append(d); d = (d + dt.timedelta(days=31)).replace(day=15)
        ms = ms or [st0]
        for d in ms:
            one[c][str(d.year)] += cap / len(ms); one_h[c][f'{d.year}H{1 if d.month <= 6 else 2}'] += cap / len(ms)
    # etes passes en mer par les cycles termines, par cohorte (printemps = mis a l'eau de janvier a juin)
    summers = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0.0]))
    for s, a, b, left, open_, wd, mo in C['cycles']:
        if left or open_ or mo < 10:
            continue
        a0, b0 = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        n = sum(1 for y in range(a0.year, b0.year + 1) if a0 <= dt.date(y, 8, 15) <= b0)
        x = summers[S[s]['co']][a[:4] + (' spring' if a0.month <= 6 else ' autumn')]; x[0] += 1; x[1] += n >= 2; x[2] += mo
    # rythme d'abattage : capacite videe par semestre (fermes videes)
    emp = collections.defaultdict(lambda: collections.defaultdict(float))
    for s, a, b, left, open_, wd, mo in C['cycles']:
        if not open_ and mo >= 6:
            emp[S[s]['co']][f"{b[:4]}H{1 if b[5:7] <= '06' else 2}"] += S[s]['cap'] or 0
    lw6 = (lw - dt.timedelta(days=182)).isoformat(); ly0, ly6 = (lw - dt.timedelta(days=365)).isoformat(), (lw - dt.timedelta(days=547)).isoformat()
    rate = collections.defaultdict(lambda: [0.0, 0.0])
    for s, a, b, left, open_, wd, mo in C['cycles']:
        if not open_:
            if lw6 < b <= lw.isoformat():
                rate[S[s]['co']][0] += S[s]['cap'] or 0
            elif ly6 < b <= ly0:
                rate[S[s]['co']][1] += S[s]['cap'] or 0
    # rapport tonnes / capacite
    ratio = {}
    for c in COS:
        R = REPORTED.get(c)
        if R:
            ys = CAL_C.get(c, CAL)
            ratio[c] = sum(R[y] for y in ys) / max(1, sum(done[c][y] for y in ys))
    avg = st.mean(ratio.values())
    for c in COS:
        ratio.setdefault(c, avg)
    # mortalite : survie janvier -> dernier mois, annee en cours contre l'an dernier
    last_m = M['latest']; lm = int(last_m[4:])
    surv = {}
    for c in COS:
        out = {}
        for y in (Y0 - 1, Y0):
            s_ = 1.0
            for mm in range(1, lm + 1):
                k = f'{y}{mm:02d}'
                v = [f['m'] for f in (M['months'].get(k) or {}).get('farms', []) if f['co'] == c and f['m'] is not None]
                if v:
                    s_ *= 1 - st.mean(v) / 100
            out[str(y)] = s_
        surv[c] = out
    # assemblage
    prev = json.load(open(HIST)) if os.path.exists(HIST) else {}
    mkey = last_m[:4] + '-' + last_m[4:]
    old = None
    for k in sorted(prev, reverse=True):
        if k < mkey:
            old = prev[k]; break
    notes = json.load(open(NOTES)) if os.path.exists(NOTES) else {}
    res = {}
    for c in COS:
        # le rapport tonnes/capacite est cale sur deux ans dont l'an dernier : on ne prend que la moitie de l'ecart (racine)
        f = (surv[c][str(Y0)] / surv[c][str(Y0 - 1)]) ** 0.5 if surv[c][str(Y0 - 1)] else 1
        t = lambda cap, adj=True: cap * ratio[c] * (f if adj else 1)
        y_done = done[c][str(Y0)]
        rows = {}
        for y in yrs:
            if y < str(Y0):
                rows[y] = {'cap': round(done[c][y]), 't': REPORTED.get(c, {}).get(y), 't_est': round(t(done[c][y], False))}
            elif y == str(Y0):
                cap = y_done + proj['central'][c][y]
                rows[y] = {'cap': round(cap), 'cap_done': round(y_done), 't_est': round(t(y_done, False) + t(proj['central'][c][y]))}
            else:
                rows[y] = {'cap': round(proj['central'][c][y]), 't_est': round(t(proj['central'][c][y])),
                           'lo': round(t(min(proj[k][c][y] for k in proj))), 'hi': round(t(max(proj[k][c][y] for k in proj)))}
        nxt = str(Y0 + 1)
        chg = 100 * (rows[nxt]['t_est'] / rows[str(Y0)]['t_est'] - 1) if rows[str(Y0)]['t_est'] else None
        # mises a l'eau par annee (capacite) et part de la cohorte de l'annee en cours qui sort l'an prochain
        stk = collections.defaultdict(float)
        for s, a, b, left, open_, wd, mo in C['cycles']:
            if not left and S[s]['co'] == c:
                stk[a[:4]] += S[s]['cap'] or 0
        coh = {f'{a}>{e}': round(v) for (a, e), v in cohort[c].items()}
        cur_stk = sum(v for (a, e), v in cohort[c].items() if a == str(Y0))
        fast_next = 0.0
        if pace.get(c):
            q1 = pace[c]['fast']
            for s, a, b, left, open_, wd, mo in C['cycles']:
                if open_ and not left and S[s]['co'] == c and a[:4] == str(Y0):
                    e = dt.date.fromisoformat(a) + dt.timedelta(days=q1 * 30.44)
                    if e.year <= Y0 + 1:
                        fast_next += S[s]['cap'] or 0
        # sensibilite : poissons mis a l'eau cette annee, sortis avant la fin de l'an prochain si le cycle dure 12, 14 ou 16 mois
        sens = {}
        for mths in (12, 14, 16):
            v = 0.0
            for s_, a, b, left, open_, wd, mo in C['cycles']:
                if open_ and not left and S[s_]['co'] == c and a[:4] == str(Y0):
                    if (dt.date.fromisoformat(a) + dt.timedelta(days=mths * 30.44)).year <= Y0 + 1:
                        v += (S[s_]['cap'] or 0) * sitef.get(s_, 1.0)
            sens[str(mths)] = round(v)
        c26n = sum(vv for (aa, ee), vv in cohort[c].items() if aa == str(Y0) and ee == str(Y0 + 1))
        res_sens = {k: {'cap': v, 'next_t': round(rows[str(Y0 + 1)]['t_est'] + (v - c26n) * ratio[c] * f) if v > c26n else rows[str(Y0 + 1)]['t_est']} for k, v in sens.items()}
        # haut de fourchette : les poissons de l'annee sortis apres 14 mois (abattage avance, comme Mowi en 2026)
        rows[str(Y0 + 1)]['hi'] = max(rows[str(Y0 + 1)]['hi'], res_sens['14']['next_t'])
        one_t = {y: round(t(one[c][y])) for y in (str(Y0), str(Y0 + 1), str(Y0 + 2))}
        one_t[str(Y0)] = round(t(y_done, False) + t(one[c][str(Y0)]))
        rows[str(Y0 + 1)]['hi'] = max(rows[str(Y0 + 1)]['hi'], one_t[str(Y0 + 1)])
        rows[str(Y0 + 1)]['lo'] = min(rows[str(Y0 + 1)]['lo'], one_t[str(Y0 + 1)])
        res[c] = {'one_summer': one_t, 'one_half': {k: round(v) for k, v in sorted(one_h[c].items()) if k[:4] in (str(Y0 + 1), str(Y0 + 2))},
                  'summers': {k: {'n': v[0], 'two_pct': round(100 * v[1] / v[0]), 'months': round(v[2] / v[0], 1)} for k, v in sorted(summers[c].items())},
                  'emptied_half': {k: round(v) for k, v in sorted(emp[c].items()) if k >= str(Y0 - 2)},
                  'rate6': {'last6': round(rate[c][0]), 'year_before': round(rate[c][1])},
                  'sens': res_sens, 'rows': rows, 'change_next': round(chg, 1) if chg is not None else None, 'ratio': round(ratio[c], 2), 'ratio_from': 'published harvest' if c in REPORTED else 'average of the other farmers',
                  'survival': {k: round(100 * (1 - v), 1) for k, v in surv[c].items()}, 'mort_factor': round(f, 3), 'pace': pace.get(c),
                  'half': {k: round(v) for k, v in sorted(half[c].items()) if k[:4] in (str(Y0), nxt, str(Y0 + 2))},
                  'age_now': {k: round(v) for k, v in age_now[c].items()}, 'stocked_cap': {y: round(v) for y, v in sorted(stk.items()) if y >= '2022'},
                  'cohort': coh, 'cur_stocked_in_sea': round(cur_stk), 'cur_stocked_fast_next': round(fast_next),
                  'notes': notes.get(c, []),
                  'hit': sorted([[S[s]['name'], sitesurv[s], round(S[s]['cap'] or 0), a] for s, a, b, left, open_, wd, mo in C['cycles'] if open_ and S[s]['co'] == c and s in sitesurv and sitef[s] < 0.85], key=lambda x: -x[1])[:6]}
        if old and c in old:
            o = old[c]
            res[c]['prev'] = {'month': old.get('_month'), 'next_t': o.get('next_t'), 'cur_t': o.get('cur_t')}
    # analyse ecrite, regeneree a chaque mise a jour
    for c in COS:
        r = res[c]; R_ = r['rows']; y0, y1, y2 = str(Y0), str(Y0 + 1), str(Y0 + 2)
        kt = lambda v: f'{v / 1000:.1f} kt'
        A = r['age_now']; tot = sum(A.values()) or 1
        mid = A.get('12–18 months', 0); old_ = A.get('18 months +', 0) + A.get('before 2021', 0); young = A.get('6–12 months', 0); baby = A.get('under 6 months', 0)
        st_ = r['stocked_cap']; P = r['pace'] or {}
        L = [f"{y1}: about {kt(R_[y1]['t_est'])} gutted (range {kt(R_[y1]['lo'])} to {kt(R_[y1]['hi'])}), {r['change_next']:+.0f} % on {y0} (about {kt(R_[y0]['t_est'])})."]
        L.append(f"In the sea now (licences): {kt(old_)} at 18 months or more, harvested this winter; {kt(mid)} at 12–18 months, the core of the first half of {y1}; {kt(young)} at 6–12 months; {kt(baby)} under 6 months.")
        if mid < 0.15 * tot:
            L.append(f"The 12–18 month class is thin ({100 * mid / tot:.0f} % of the licences with fish): few farms were stocked between mid-{Y0 - 1} and the end of {Y0 - 1}, which leaves a gap in the first half of {y1} at the usual pace. If the farmer keeps fish to one summer at sea, the fish stocked in spring {y0} (6–12 months now) are harvested in that first half and fill the gap.")
        L.append(f"Licences stocked: {kt(st_.get(str(Y0 - 2), 0))} in {Y0 - 2}, {kt(st_.get(str(Y0 - 1), 0))} in {Y0 - 1}, {kt(st_.get(y0, 0))} in {y0} so far.")
        c25, c26 = r['cohort'].get(f'{Y0 - 1}>{y1}', 0), r['cohort'].get(f'{y0}>{y1}', 0)
        L.append(f"Where {y1} comes from (central pace, licences adjusted for losses): {kt(c25)} from fish stocked in {Y0 - 1}, {kt(c26)} from fish stocked in {y0}.")
        if P:
            L.append(f"Usual cycle: {P['median']:.0f} months at sea (half of cycles between {P['q1']:.0f} and {P['q3']:.0f}; complete cycles rarely under {P['fast']:.0f}).")
        S_ = r['sens']
        L.append(f"If the {y0} fish are harvested after 12, 14 or 16 months at sea, {y1} would reach about " + ', '.join(f"{kt(S_[k]['next_t'])}" for k in ('12', '14', '16')) + f" (instead of {kt(R_[y1]['t_est'])}). Early harvests to escape the summer, as Mowi did in 2026, shorten cycles and pull these fish forward.")
        o = r['one_summer']
        L.append(f"If {c} harvests every fish before its second summer at sea: {kt(o[y1])} in {y1} (first half {kt(r['one_half'].get(y1 + 'H1', 0) * r['ratio'] * r['mort_factor'])}, second half {kt(r['one_half'].get(y1 + 'H2', 0) * r['ratio'] * r['mort_factor'])}), against {kt(R_[y1]['t_est'])} at its usual pace.")
        SU = {k: v for k, v in r['summers'].items() if k[:4] <= str(Y0 - 2)}
        if SU:
            old_k = [k for k in SU if k[:4] in (str(Y0 - 5), str(Y0 - 4))]; new_k = [k for k in SU if k[:4] in (str(Y0 - 3), str(Y0 - 2))]
            agg = lambda ks: (sum(SU[k]['n'] * SU[k]['two_pct'] for k in ks) / max(1, sum(SU[k]['n'] for k in ks)), sum(SU[k]['n'] * SU[k]['months'] for k in ks) / max(1, sum(SU[k]['n'] for k in ks)))
            if old_k and new_k:
                (p_o, m_o), (p_n, m_n) = agg(old_k), agg(new_k)
                L.append(f"Time at sea: fish stocked in {Y0 - 5}–{Y0 - 4} spent {m_o:.0f} months at sea and {p_o:.0f} % of them went through two summers; for fish stocked in {Y0 - 3}–{Y0 - 2}, {m_n:.0f} months and {p_n:.0f} % (finished cycles only, so the latest years lean short).")
        E_ = r['emptied_half']; rt = r['rate6']
        hh = [f"{k[:4]} {('first' if k[-1] == '1' else 'second')} half {kt(E_.get(k, 0))}" for k in (f'{Y0 - 1}H1', f'{Y0 - 1}H2', f'{y0}H1', f'{y0}H2')]
        L.append(f"Harvest pace (licences of farms emptied): " + ', '.join(hh) + f". Last 6 months: {kt(rt['last6'])}, against {kt(rt['year_before'])} a year earlier.")
        sv = r['survival']
        L.append(f"Mortality, January to {['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][int(M['latest'][4:]) - 1]}: {sv.get(y0, 0):.1f} % of fish this year against {sv.get(str(Y0 - 1), 0):.1f} % last year (average farm, Salmon Scotland).")
        if r['hit']:
            L.append('Farms with heavy losses since stocking: ' + '; '.join(f"{h[0]} ({h[1]:.0f} % lost since {h[3][:7]})" for h in r['hit'][:4]) + '. Their licences are cut accordingly.')
        rep = REPORTED.get(c, {})
        chk = [f"{y}: {kt(R_[y]['t_est'])} against {kt(rep[y])} published" for y in (str(Y0 - 2), str(Y0 - 1)) if y in rep and y in R_]
        CP = json.load(open(os.path.join(D, 'scotland_companies.json'))).get('companies', {})
        cp = next((v for k, v in CP.items() if k.split()[0] == c.split()[0]), None)
        if cp and (cp.get('ytd') or {}).get(y0):
            chk.append(f"{y0}: {kt(R_[y0]['t_est'])} by the method; {c} had harvested {kt(cp['ytd'][y0])} to {cp['ytd'].get('to', '')}")
        if chk:
            L.append('Check on past years (method against published harvest): ' + '; '.join(chk) + '.')
        else:
            L.append(f"No published harvest for {c}: tonnes use the average ratio of the other farmers ({r['ratio']:.2f} t per tonne of licence emptied), so read the change more than the level.")
        if r.get('prev') and r['prev'].get('next_t'):
            d_ = R_[y1]['t_est'] - r['prev']['next_t']
            L.append(f"Since the {r['prev']['month']} update: {y1} {'+' if d_ >= 0 else '−'}{kt(abs(d_))}.")
        r['story'] = L
    tot = lambda f_: sum(f_(res[c]) for c in COS)
    t0, t1 = tot(lambda r: r['rows'][str(Y0)]['t_est']), tot(lambda r: r['rows'][str(Y0 + 1)]['t_est'])
    o1 = tot(lambda r: r['one_summer'][str(Y0 + 1)])
    kt = lambda v: f'{v / 1000:.1f} kt'
    y1 = str(Y0 + 1)
    h1c = tot(lambda r: r['half'].get(y1 + 'H1', 0) * r['ratio'] * r['mort_factor']); h1o = tot(lambda r: r['one_half'].get(y1 + 'H1', 0) * r['ratio'] * r['mort_factor'])
    summ = [f"Five main farmers: {kt(t1)} in {y1} at their usual pace ({100 * (t1 / t0 - 1):+.0f} % on {Y0}); about the same, {kt(o1)}, if every fish is harvested before its second summer at sea. "
            f"The timing is what differs: first half {y1} {kt(h1c)} at the usual pace, {kt(h1o)} with one summer at sea."]
    for c in COS:
        r = res[c]; c1 = r['change_next']; o = r['one_summer'][y1]; R_ = r['rows']
        h1 = r['half'].get(y1 + 'H1', 0) * r['ratio'] * r['mort_factor']; oh1 = r['one_half'].get(y1 + 'H1', 0) * r['ratio'] * r['mort_factor']
        summ.append(f"{c}: {kt(R_[y1]['t_est'])} ({c1:+.0f} %), first half {kt(h1)}; with one summer at sea {kt(o)}, first half {kt(oh1)}.")
    CP = json.load(open(os.path.join(D, 'scotland_companies.json'))).get('companies', {}).get('Mowi Scotland', {})
    q3 = (CP.get('quarters') or {}).get(f'{Y0}Q3'); ytd = (CP.get('ytd') or {}).get(str(Y0))
    if q3 and ytd:
        mh1 = ytd - q3; oh = res['Mowi']['one_half'].get(y1 + 'H1', 0) * res['Mowi']['ratio'] * res['Mowi']['mort_factor']
        summ.insert(1, f"Reality check: Mowi's record first half was {kt(mh1)} in {Y0}, when it harvested early to avoid the summer. One summer at sea for every fish would mean {kt(oh)} in the first half of {y1}, more than its plants handled this year: expect something between the two paces, with a heavier first half than the usual pace says.")
    out_summary = summ
    snap = {c: {'next_t': res[c]['rows'][str(Y0 + 1)]['t_est'], 'cur_t': res[c]['rows'][str(Y0)]['t_est']} for c in COS}
    snap['_month'] = mkey
    prev[mkey] = snap
    json.dump(prev, open(HIST, 'w'), indent=0)
    out = {'meta': {'built': dt.date.today().isoformat(), 'lice_last_week': C['meta']['last_week'], 'mortality_month': mkey, 'year': Y0,
                    'calibration_years': list(CAL),
                    'method': ('Every farm with fish is emptied after the farmer\'s usual cycle length (cycles stocked and finished since 2021; fast, central, slow = shortest quarter, middle half, longest quarter of cycles). '
                               'Licence capacity emptied becomes tonnes with the farmer\'s own ratio of harvest to capacity emptied in 2024–2025, then is corrected by this year\'s survival against last year\'s (Salmon Scotland). '
                               'Fish not yet stocked are not counted. Farmers\' own harvest guidance is not used.')},
           'summary': out_summary, 'farmers': res}
    json.dump(out, open(OUT, 'w'), indent=0, ensure_ascii=False, allow_nan=False)
    for c in COS:
        r = res[c]['rows']
        print(c.ljust(20), {y: (r[y]['cap'], r[y].get('t'), r[y]['t_est'], r[y].get('lo'), r[y].get('hi')) for y in r}, 'chg', res[c]['change_next'], 'ratio', res[c]['ratio'], 'f', res[c]['mort_factor'], res[c]['half'])


if __name__ == '__main__':
    main()
