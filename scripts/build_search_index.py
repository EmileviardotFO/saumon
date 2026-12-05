#!/usr/bin/env python3
"""Index de recherche du nouveau site (docs/site/).

Lit    : data/app/manifest.json et chaque ecran du format commun (chiffres, bulles, graphiques, tableaux,
         classements, phrases du resume, actualites), plus les registres de data/data.json :
         etablissements agrees Mattilsynet (numero d'agrement = numero de packing), sites d'elevage et
         capacites MTB (BarentsWatch / Fiskeridirektoratet), usines agreees pour la Chine (GACC).
Ecrit  : data/search.json : une liste d'entrees [genre, titre, valeur, contexte, lien] et, sous `weeks`, les
         statistiques norvegiennes de chaque semaine depuis 2018 (prix et volumes exportes SSB, prix spot et
         repartition par taille Akvafakta, poux, temperature et traitements BarentsWatch) pour repondre a une
         recherche du type « week 44 2025 » ; et, sous `ents`, les registres relies entre eux (agrement ->
         fermier -> sites -> zone de production, avec les releves de la zone et les poux par site) pour
         repondre a « N169 », a un nom de ferme ou a « zone 9 ».
         data/search_months.json : les chiffres mensuels par pays et par bassin depuis 2018, charges seulement quand la
         recherche nomme un pays ou un mois (« China September », « France », « octobre 2025 ») : exports
         norvegiens par destination (SSB), imports declares par la Chine, les Etats-Unis, chaque pays de l'UE,
         le Royaume-Uni et la Suisse, exports declares par les autres bassins (Chili, Feroe, Ecosse,
         Islande, Canada, Australie) par destination, et le registre de biomasse norvegien du mois.
Lancer : python3 scripts/build_search_index.py   (appele aussi a la fin de build_app_views.py)

Idempotent : le fichier est reecrit en entier. Une source absente ou mal formee est sautee et signalee
par une ligne ATTENTION ; le reste de l'index est ecrit quand meme. Aucune donnee privee : uniquement ce
qui est deja publie dans data/.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'search.json')


def load(rel):
    try:
        with open(os.path.join(DATA, rel), encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:  # source absente ou illisible : on continue sans elle
        print(f'ATTENTION {rel} illisible ({type(e).__name__}) : partie sautee')
        return None


def txt(v):
    if v is None:
        return ''
    if isinstance(v, float):
        return f'{v:,.2f}'.rstrip('0').rstrip('.').replace(',', ' ')
    return str(v).strip()


def pct(v):
    return f'{v:+.1f} %'.replace('-', '−') if isinstance(v, (int, float)) else txt(v)


def screen_entries(cat, scr, d):
    """Entrees tirees d'un ecran. Lien = #/categorie/ecran."""
    link = f"#/{cat['id']}/{scr['id']}"
    where = f"{cat['title']} · {scr['title']}"
    out = [['page', where, '', txt(d.get('intro'))[:140], link]]
    h = d.get('headline') or {}
    if h.get('label'):
        val = txt(h.get('value')) + (' ' + txt(h['unit']) if h.get('unit') else '')
        if h.get('change') is not None:
            val += ' (' + pct(h['change']) + ')'
        out.append(['fig', txt(h['label']), val, where, link])
        for e in h.get('extras') or []:
            if len(e) >= 2:
                out.append(['fig', txt(e[0]), txt(e[1]), (txt(e[2]) + ' · ' if len(e) > 2 and e[2] else '') + where, link])
    for t in d.get('tiles') or []:
        if len(t) >= 2:
            val = txt(t[1]) + (' · ' + txt(t[3]) if len(t) > 3 and t[3] else '')
            out.append(['fig', txt(t[0]), val, (txt(t[2]) + ' · ' if len(t) > 2 and t[2] else '') + where, link])
    charts = list(d.get('charts') or []) + list((d.get('details') or {}).get('hero') or [])
    seen = set()
    for c in charts:
        title = txt(c.get('title'))
        if not title or title in seen or not c.get('groups'):
            continue
        seen.add(title)
        g = c['groups'][-1]
        vals = [v for v in g.get('vals', []) if isinstance(v, (int, float))]
        out.append(['chart', title, txt(vals[-1]) if vals else '', f"latest: {txt(g.get('label'))} · {where}", link])
    for s in d.get('sections') or []:
        cols = s.get('cols') or []
        for r in s.get('rows') or []:
            if not r:
                continue
            rest = ' · '.join(f"{txt(cols[i]) + ' ' if i < len(cols) and cols[i] else ''}{txt(x)}" for i, x in enumerate(r) if i and txt(x))
            out.append(['row', txt(r[0]), rest[:160], f"{txt(s.get('title'))} · {where}", link])
    for rk in d.get('rankings') or []:
        for r in rk.get('rows') or []:
            out.append(['fig', f"{txt(r.get('label'))} · {txt(rk.get('title'))}", txt(r.get('value')), (txt(r.get('sub'))[:120] + ' · ' if r.get('sub') else '') + where, link])
    p = d.get('price_table') or {}
    for r in p.get('rows') or []:
        vals = ' · '.join(f"{txt(v.get('price'))} {txt(v.get('cur'))}" for v in r.get('vals') or [])
        out.append(['fig', f"{txt(p.get('title'))} · {txt(r.get('label'))}", vals, where, link])
    for s in d.get('summary') or []:
        out.append(['text', txt(s)[:220], '', where, link])
    for x in d.get('drivers') or []:
        if len(x) >= 2:
            out.append(['text', txt(x[1]), '', (txt(x[2])[:140] + ' · ' if len(x) > 2 and x[2] else '') + where, link])
    for n in d.get('news') or []:
        if n.get('title') and str(n.get('url', '')).startswith('http'):
            out.append(['news', txt(n['title'])[:200], '', ' · '.join(x for x in [txt(n.get('source')), txt(n.get('date'))] if x), n['url']])
    return out


def register_entries(D):
    """Registres publics : agrements, sites, capacites, usines agreees pour la Chine."""
    out = []
    est = (D.get('establishments') or {}).get('rows') or []
    for r in est:
        if len(r) >= 7:
            out.append(['reg', txt(r[1]), 'approval ' + txt(r[0]),
                        f"Approved establishment, Norway (Mattilsynet) · {txt(r[4])} {txt(r[5])} · activities {', '.join(r[6]) if isinstance(r[6], list) else txt(r[6])} · org {txt(r[2])}", ''])
    bw = D.get('bw_register') or {}
    names = bw.get('site_name') or {}
    for no, name in names.items():
        org = (bw.get('site_org') or {}).get(no)
        po = (bw.get('site_po') or {}).get(no)
        cap = (bw.get('site_cap') or {}).get(no)
        ctx = 'Farm site, Norway' + (f' · {org}' if org else '') + (f' · production zone {po}' if po else '') + (f' · {cap} t licence' if cap else '')
        out.append(['reg', txt(name), 'site ' + txt(no), ctx, ''])
    for g in bw.get('mtb_groups') or []:
        if g.get('group'):
            out.append(['reg', txt(g['group']), f"{g.get('mtb', 0):,} t MTB".replace(',', ' '), f"Licence capacity at sea, Norway · {g.get('licences', '?')} licences", ''])
    ch = D.get('china') or {}
    cols = ch.get('cols') or []
    for r in ch.get('rows') or []:
        x = dict(zip(cols, r))
        if x.get('name'):
            out.append(['reg', txt(x['name']), txt(x.get('china_reg_no')),
                        f"Approved for export to China (GACC) · plant {txt(x.get('org_no'))} · {txt(x.get('status'))} to {txt(x.get('end_date'))}", ''])
    return out


ZONES = {1: 'Svenskegrensen–Jæren', 2: 'Ryfylket', 3: 'Karmøy–Sotra', 4: 'Nordhordland–Stadt', 5: 'Stadt–Hustadvika',
         6: 'Nordmøre–Sør-Trøndelag', 7: 'Nord-Trøndelag–Bindal', 8: 'Helgeland–Bodø', 9: 'Vestfjorden–Vesterålen',
         10: 'Andøya–Senja', 11: 'Kvaløya–Loppa', 12: 'Vest-Finnmark', 13: 'Øst-Finnmark'}
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def fold(s):
    import unicodedata
    s = str(s).lower().replace('ø', 'o').replace('æ', 'ae').replace('å', 'a')
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def linked_registers(D):
    """Registres relies : etablissements, sites, groupes (fermiers) et zones de production."""
    bw = D.get('bw_register') or {}
    groups = [[g.get('group'), g.get('mtb'), g.get('licences'), g.get('po') or {}, g.get('holders') or []] for g in bw.get('mtb_groups') or [] if g.get('group')]
    # un etablissement est rattache a un fermier quand le nom du groupe ou d'un titulaire ouvre son nom
    keys = []
    for g in groups:
        for nme in [g[0]] + g[4]:
            f = fold(nme).replace(' as', '').strip()
            if len(f) >= 4:
                keys.append((f, g[0]))
    keys.sort(key=lambda x: -len(x[0]))
    est = []
    for r in (D.get('establishments') or {}).get('rows') or []:
        if len(r) < 7:
            continue
        f = fold(r[1])
        grp = next((g for k, g in keys if f.startswith(k + ' ') or f == k or f.startswith(k)), None)
        est.append([r[0], r[1], r[2], r[3], r[4], r[5], r[6] if isinstance(r[6], list) else [r[6]], grp])
    # poux et temperature par site : les 12 dernieres semaines connues
    SL = None
    try:
        with open(os.path.join(DATA, 'bw_site_lice.json'), encoding='utf-8') as fh:
            SL = json.load(fh)
    except Exception as e:
        print(f'ATTENTION bw_site_lice.json illisible ({type(e).__name__}) : fiches de site sans poux')
    wk = (SL or {}).get('weeks') or []
    sites = []
    for no, name in (bw.get('site_name') or {}).items():
        lice = ((SL or {}).get('sites') or {}).get(no) or []
        temp = ((SL or {}).get('temp') or {}).get(no) or []
        sites.append([no, name, (bw.get('site_org') or {}).get(no), (bw.get('site_po') or {}).get(no), (bw.get('site_cap') or {}).get(no),
                      lice[-12:], next((x for x in reversed(temp) if x is not None), None)])
    # releves par zone : dernier mois du registre de biomasse et derniere semaine BarentsWatch, avec l'an passe
    rec = [r for r in D.get('records') or [] if r.get('po')]
    zones = {}
    if rec:
        ly, lm = max((r['year'], r['month']) for r in rec)
        def month(po, y, m):
            x = next((r for r in rec if r['po'] == po and r['year'] == y and r['month'] == m), None)
            if not x:
                return None
            n, h = x.get('behfisk_stk') or 0, x.get('uttak_stk') or 0
            return [round(n / 1e6, 1), round((x.get('biomasse_kg') or 0) / 1e6, 1), round((x.get('uttak_kg') or 0) / 1e6, 1),
                    round((x.get('dodfisk_stk') or 0) / n * 100, 2) if n else None, round((x.get('uttak_kg') or 0) / h, 2) if h else None]
        bwr = (D.get('bw_weekly') or {}).get('rows') or []
        last = max(((x['y'], x['w']) for x in bwr), default=None)
        def week(po, y, w):
            xs = sorted([x for x in bwr if x['po'] == po and x['y'] == y and w - 3 <= x['w'] <= w], key=lambda x: x['w'])
            lice = next((x['lice'] for x in reversed(xs) if x.get('lice') is not None), None)
            tmp = next((x['t'] for x in reversed(xs) if x.get('t') is not None), None)
            return [round(lice, 3) if lice is not None else None, round(tmp, 1) if tmp is not None else None, sum(sum((x.get('trt') or {}).values()) for x in xs)]
        for po, nme in ZONES.items():
            zones[po] = {'name': nme, 'month': f'{MON[lm - 1]} {ly}', 'm': month(po, ly, lm), 'm_ly': month(po, ly - 1, lm),
                         'week': f'week {last[1]} {last[0]}' if last else '', 'w': week(po, *last) if last else None, 'w_ly': week(po, last[0] - 1, last[1]) if last else None}
    return {'est': est, 'sites': sites, 'groups': groups, 'zones': zones, 'lice_weeks': wk[-12:]}


FIRST_MONTH = 201801   # chaque source remonte aussi loin qu'elle existe (SSB, Chine, Etats-Unis, Suisse : 2018)
FORMS = ['Fresh whole', 'Frozen whole', 'Fresh fillets', 'Frozen fillets', 'Smoked']
PACIFIC = {'US', 'CN', 'RU', 'VN', 'TH', 'JP', 'NZ', 'UA', 'TR', 'KR'}
ORIGIN = {'NO': 'Norway', 'FO': 'Faroes', 'GB': 'Scotland', 'IS': 'Iceland', 'CL': 'Chile', 'CA': 'Canada', 'AU': 'Australia', 'DK': 'Denmark',
          'PL': 'Poland', 'NL': 'Netherlands', 'DE': 'Germany', 'FR': 'France', 'ES': 'Spain', 'IT': 'Italy', 'LT': 'Lithuania', 'BE': 'Belgium',
          'IE': 'Ireland', 'FI': 'Finland', 'SE': 'Sweden', 'LV': 'Latvia', 'CZ': 'Czechia', 'EE': 'Estonia', 'PT': 'Portugal', 'AT': 'Austria'}


def months_cube(D):
    """Chiffres mensuels par pays. Lignes d'import : [aaaamm, origine, forme (indice de FORMS), tonnes, prix par kg]."""
    out = {'forms': FORMS, 'imp': {}, 'nox': {}, 'reg': []}
    def add(code, name, src, cur, ym, origin, form, tonnes, value):
        if ym < FIRST_MONTH or not tonnes or tonnes < 0.5:
            return
        m = out['imp'].setdefault(code, {'name': name, 'src': src, 'cur': cur, 'acc': {}})
        a = m['acc'].setdefault((ym, origin, form), [0.0, 0.0])
        a[0] += tonnes
        a[1] += value or 0
    # Chine : douanes chinoises, par pays d'origine (frais) ; le congele n'a que son total
    for m in (load('china_customs.json') or {}).get('months') or []:
        for o, v in (m.get('origins') or {}).items():
            add('CN', 'China', 'Chinese customs, by country of origin', '$', m['k'], o, 0, v.get('t'), (v.get('t') or 0) * (v.get('usd_kg') or 0))
        if m.get('frozen_t'):
            add('CN', 'China', '', '$', m['k'], 'All origins', 1, m['frozen_t'], 0)
    # Etats-Unis : Census, [aaaamm, pays, forme, tonnes, milliers de dollars, ...]
    for r in (load('us_imports.json') or {}).get('rows') or []:
        if len(r) >= 5 and r[2] in (0, 1, 2, 3, 5):
            add('US', 'United States', 'US Census Bureau, by country of origin', '$', r[0], ORIGIN.get(r[1], r[1]), {5: 4}.get(r[2], r[2]), r[3], r[4])
    # Union europeenne : Eurostat, par pays d'expedition (ce qui passe par la Suede est compte en Norvege)
    eu = load('eurostat.json') or {}
    names = {}
    for r in eu.get('rows') or []:
        ym, rep, par, prod, flow, tonnes, val = r[:7]
        if flow != 1 or prod not in (0, 1, 2, 3, 5) or par in ('ZZ', 'QV') or (prod != 0 and par in PACIFIC):
            continue
        par = 'NO' if par == 'SE' and rep != 'SE' else par
        add(rep, ORIGIN.get(rep, rep), 'Eurostat, by country of dispatch', '€', ym, ORIGIN.get(par, par), {5: 4}.get(prod, prod), tonnes, val)
    # Royaume-Uni : HMRC, en livres converties en euros au taux du mois
    nt = load('national_trade.json') or {}
    fx = ((nt.get('meta') or {}).get('fx') or {}).get('GBP') or {}
    for r in (load('national_imports.json') or {}).get('rows') or []:
        ym, rep, par, prod, flow, tonnes, val = r[:7]
        if rep == 'GB' and flow == 1 and prod in (0, 1, 2, 3, 5) and not (prod != 0 and par in PACIFIC) and fx.get(str(ym)):
            add('GB', 'United Kingdom', 'HMRC, by country of origin', '€', ym, ORIGIN.get(par, par), {5: 4}.get(prod, prod), tonnes, val / fx[str(ym)])
    # Suisse : douanes suisses, par pays d'origine
    tn = {'0302.1400': 0, '0303.1300': 1, '0304.4100': 2, '0304.8100': 3, '0305.4100': 4}
    for r in (load('swiss_imports.json') or {}).get('rows') or []:
        if len(r) >= 6 and r[1] in tn and not (tn[r[1]] != 0 and r[2] in PACIFIC):
            add('CH', 'Switzerland', 'Swiss customs, by country of origin', '€', r[0], ORIGIN.get(r[2], r[2]), tn[r[1]], r[3] / 1000, r[5] / 1000)
    for code, m in out['imp'].items():
        m['rows'] = [[k[0], k[1], k[2], round(a[0], 1), round(a[1] / a[0], 2) if a[1] else None] for k, a in sorted(m.pop('acc').items())]
        m['src'] = m['src'] or 'customs'
    # Norvege : exports SSB par destination, [aaaamm, produit, pays, kg, NOK]
    sx = D.get('ssb_exports') or {}
    prods = list((sx.get('meta') or {}).get('products', {}).values())
    cn = {k: v.get('name') for k, v in ((sx.get('meta') or {}).get('countries') or {}).items()}
    out['nox'] = {'products': prods, 'countries': cn, 'src': 'Statistics Norway (SSB), exports by destination',
                  'rows': [[r[0], r[2], r[1], round(r[3] / 1000, 1), round(r[4] / r[3], 2) if r[3] else None] for r in sx.get('rows') or [] if r[0] >= FIRST_MONTH and r[3]]}
    # autres bassins : exports declares par destination, [aaaamm, bassin, destination, forme, tonnes, EUR/kg]
    acc2 = {}
    for r in nt.get('rows') or []:
        if len(r) >= 7 and r[3] in (0, 1, 2, 3, 5) and r[0] >= FIRST_MONTH and r[4]:
            a = acc2.setdefault((r[0], r[1], r[2], {5: 4}.get(r[3], r[3])), [0.0, 0.0])
            a[0] += r[4]
            a[1] += r[6] or 0
    out['ox'] = {'names': {'CL': 'Chile', 'FO': 'Faroe Islands', 'GB': 'Scotland (United Kingdom)', 'IS': 'Iceland', 'CA': 'Canada', 'AU': 'Australia (Tasmania)'},
                 'src': {k: (v.get('source') or '').split(',')[0].split(' (')[0] for k, v in ((nt.get('meta') or {}).get('sources') or {}).items() if isinstance(v, dict)},
                 'rows': [[k[0], k[1], k[2], k[3], round(a[0], 1), round(a[1] / a[0], 2) if a[1] else None] for k, a in sorted(acc2.items()) if a[0] >= 1]}
    # Norvege : registre de biomasse du mois, zones 1 a 13 : [aaaamm, poissons abattus M, kt vif, morts M, poissons en mer M, biomasse kt]
    acc = {}
    for r in D.get('records') or []:
        if r.get('po') and r['year'] * 100 + r['month'] >= FIRST_MONTH:
            a = acc.setdefault(r['year'] * 100 + r['month'], [0.0] * 5)
            for i, k in enumerate(('uttak_stk', 'uttak_kg', 'dodfisk_stk', 'behfisk_stk', 'biomasse_kg')):
                a[i] += r.get(k) or 0
    out['reg'] = [[ym] + [round(v / 1e6, 2) for v in a] for ym, a in sorted(acc.items())]
    return out


SIZES = ['1-2', '2-3', '3-4', '4-5', '5-6', '6-7', '7-8', '8-9', '9+']


def week_stats(D):
    """Une fiche par semaine ISO : {'2026-48': {'ssb': [...], 'spot': {...}, 'bw': [...]}}."""
    W = {}
    def slot(y, w):
        return W.setdefault(f'{y}-{w:02d}', {})
    for r in (D.get('ssb_weekly') or {}).get('rows') or []:
        # [aaaass, produit (0 frais, 1 congele), tonnes, NOK/kg]
        if len(r) >= 4:
            s = slot(r[0] // 100, r[0] % 100).setdefault('ssb', [None, None, None, None])
            s[r[1] * 2], s[r[1] * 2 + 1] = r[2], r[3]
    for r in D.get('weekly') or []:
        # le rapport de la semaine N donne les prix et les tailles de la semaine N-1
        pw, rw, ry = r.get('price_week'), r.get('report_week'), r.get('report_year')
        if not pw or not rw or not ry:
            continue
        y = ry if pw <= rw else ry - 1
        slot(y, pw)['spot'] = {'avg': r.get('p_avg'), 'p': [r.get('p_' + k) for k in SIZES], 'sh': [r.get('sh_' + k) for k in SIZES],
                               's5': r.get('sh_5plus'), 's6': r.get('sh_6plus'), 'src': (r.get('src') or '').split(',')[0]}
    acc = {}
    for x in (D.get('bw_weekly') or {}).get('rows') or []:
        a = acc.setdefault((x.get('y'), x.get('w')), {'l': [], 't': [0.0, 0], 'n': 0})
        if x.get('lice') is not None:
            a['l'].append(x['lice'])
        if x.get('t') is not None and x.get('nt'):
            a['t'][0] += x['t'] * x['nt']
            a['t'][1] += x['nt']
        a['n'] += sum((x.get('trt') or {}).values())
    for (y, w), a in acc.items():
        if y and w:
            # poux : moyenne simple des zones ; temperature : moyenne ponderee par le nombre de sites
            slot(y, w)['bw'] = [round(sum(a['l']) / len(a['l']), 3) if a['l'] else None, round(a['t'][0] / a['t'][1], 2) if a['t'][1] else None, a['n']]
    return dict(sorted(W.items()))


def main():
    entries = []
    man = load('app/manifest.json')
    n_scr = 0
    for cat in (man or {}).get('categories', []):
        for scr in cat.get('screens', []):
            d = load(scr.get('file', ''))
            if not isinstance(d, dict):
                continue
            try:
                entries += screen_entries(cat, scr, d)
                n_scr += 1
            except Exception as e:
                print(f"ATTENTION ecran {scr.get('id')} non indexe ({type(e).__name__}: {e})")
    n_fig = len(entries)
    D = load('data.json')
    weeks, ents = {}, {}
    if isinstance(D, dict):
        try:
            entries += register_entries(D)
        except Exception as e:
            print(f'ATTENTION registres non indexes ({type(e).__name__}: {e})')
        try:
            ents = linked_registers(D)
        except Exception as e:
            print(f'ATTENTION registres relies non construits ({type(e).__name__}: {e})')
        try:
            weeks = week_stats(D)
        except Exception as e:
            print(f'ATTENTION fiches par semaine non construites ({type(e).__name__}: {e})')
    # une seule fois chaque entree (un meme titre d'actualite revient sur plusieurs ecrans)
    seen, uniq = set(), []
    for e in entries:
        key = (e[0], e[1], e[2], e[4] if e[0] == 'news' else e[3])
        if e[1] and key not in seen:
            seen.add(key)
            uniq.append(e)
    try:
        cube = months_cube(D if isinstance(D, dict) else {})
        mp = os.path.join(DATA, 'search_months.json')
        with open(mp, 'w', encoding='utf-8') as f:
            json.dump(cube, f, ensure_ascii=False, separators=(',', ':'))
        print(f"search_months.json : {len(cube['imp'])} marches, {sum(len(m['rows']) for m in cube['imp'].values())} lignes d'import, {len(cube['nox'].get('rows', []))} lignes d'export norvegien, {len(cube['ox']['rows'])} des autres bassins, {os.path.getsize(mp) // 1024} Ko")
    except Exception as e:
        print(f'ATTENTION chiffres mensuels non construits ({type(e).__name__}: {e})')
    out = {'meta': {'built': (man or {}).get('built'), 'cols': ['kind', 'title', 'value', 'context', 'link'],
                    'kinds': {'page': 'page', 'fig': 'figure', 'chart': 'chart', 'row': 'table row', 'text': 'sentence', 'news': 'news', 'reg': 'register'}},
           'weeks': weeks, 'ents': ents, 'rows': uniq}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print(f'search.json : {len(uniq)} entrees ({n_scr} ecrans, {n_fig} tirees des ecrans, {len(uniq) - min(len(uniq), n_fig)} de registres), {len(weeks)} semaines, {os.path.getsize(OUT) // 1024} Ko')


if __name__ == '__main__':
    main()
