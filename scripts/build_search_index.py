#!/usr/bin/env python3
"""Index de recherche du nouveau site (docs/site/).

Lit    : data/app/manifest.json et chaque ecran du format commun (chiffres, bulles, graphiques, tableaux,
         classements, phrases du resume, actualites), plus les registres de data/data.json :
         etablissements agrees Mattilsynet (numero d'agrement = numero de packing), sites d'elevage et
         capacites MTB (BarentsWatch / Fiskeridirektoratet), usines agreees pour la Chine (GACC).
Ecrit  : data/search.json : une liste d'entrees [genre, titre, valeur, contexte, lien] et, sous `weeks`, les
         statistiques norvegiennes de chaque semaine depuis 2018 (prix et volumes exportes SSB, prix spot et
         repartition par taille Akvafakta, poux, temperature et traitements BarentsWatch) pour repondre a une
         recherche du type « week 44 2025 ».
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
    weeks = {}
    if isinstance(D, dict):
        try:
            entries += register_entries(D)
        except Exception as e:
            print(f'ATTENTION registres non indexes ({type(e).__name__}: {e})')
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
    out = {'meta': {'built': (man or {}).get('built'), 'cols': ['kind', 'title', 'value', 'context', 'link'],
                    'kinds': {'page': 'page', 'fig': 'figure', 'chart': 'chart', 'row': 'table row', 'text': 'sentence', 'news': 'news', 'reg': 'register'}},
           'weeks': weeks, 'rows': uniq}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print(f'search.json : {len(uniq)} entrees ({n_scr} ecrans, {n_fig} tirees des ecrans, {len(uniq) - min(len(uniq), n_fig)} de registres), {len(weeks)} semaines, {os.path.getsize(OUT) // 1024} Ko')


if __name__ == '__main__':
    main()
