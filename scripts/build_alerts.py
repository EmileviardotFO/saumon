#!/usr/bin/env python3
"""
Alertes pour les notifications de l'app iPhone : data/alerts.json.

    python3 scripts/build_alerts.py

L'app lit ce fichier (en arriere-plan, puis par push Apple quand le compte developpeur sera ouvert) et n'affiche que
les categories choisies dans ses reglages. Quatre categories :
  supply  - une news qui touche l'offre : mortalite chiffree, revision de guidance ou de recolte, gros episode
            biologique. Les titres des 3 derniers jours (sujets du jour et veille mortalite) sont tries par Claude Haiku,
            qui regroupe les articles d'un meme evenement et ecarte ce qui a deja fait l'objet d'une alerte.
            Sans cle ou au-dela du plafond mensuel (claude_budget.py) : regles par mots-cles, titres anglais seulement.
  prices  - chaque nouvelle semaine SSB : prix moyen a l'export du saumon norvegien frais ; « flash » si +-5 % ou plus
            sur la semaine.
  data    - une nouvelle periode de donnees sur un ecran suivi (mortalite ecossaise, sante en Norvege, douanes...).
  brief   - le point hebdomadaire par bassin ecrit par Claude est pret.

Le fichier garde aussi l'etat (titres deja juges, derniere semaine de prix, periodes deja vues) pour ne jamais
renvoyer deux fois la meme alerte. L'app, a sa premiere lecture, marque tout l'existant comme vu (pas de rafale).
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claude_budget  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'alerts.json')
MODEL = os.environ.get('ALERT_MODEL', 'claude-haiku-5-5')
KEEP_DAYS = 45
NAMES = {'NO': 'Norway', 'CL': 'Chile', 'GB': 'Scotland', 'FO': 'Faroe Islands', 'IS': 'Iceland', 'CA': 'Canada',
         'AU': 'Tasmania', 'IE': 'Ireland', 'NZ': 'New Zealand', 'US': 'United States'}
# ecrans suivis pour la categorie « data » : id de l'ecran -> nom lisible
WATCHED = {'gb_mortality': 'Scotland mortality', 'no_health': 'Norway fish health', 'is_bio': 'Iceland biology',
           'now_no': 'Norway exports', 'now_cl': 'Chile customs', 'now_fo': 'Faroe exports', 'now_gb': 'Scotland exports',
           'markets': 'World trade', 'us_prices': 'US import prices'}

PROMPT = """You sort salmon industry headlines for push notifications sent to a salmon market analyst.
Alert ONLY on news that changes farmed Atlantic salmon supply: fish deaths with a size (tonnes, number of fish, share of
biomass), cuts or raises of harvest volume or guidance, large biological events (algae, jellyfish, disease outbreak,
storm, low oxygen) at farms, or a regulation that directly changes volumes. Ignore results, deals, people, markets,
opinion, minor incidents and anything already in "already_alerted".
Several headlines about the same event make ONE alert. Use only facts in the headlines; never invent a figure.
Most headlines are not alerts: answer with very few items, usually zero to three.
Answer with a JSON array only, no comment, maybe empty: [{"items": [k, ...], "basin": "NO|CL|GB|FO|IS|CA|AU|IE|NZ|US",
"title": "English, under 75 characters, starts with the company or place", "body": "English, one sentence under 140
characters, what happened and why it matters for supply"}]"""

SUPPLY_WORDS = re.compile(r'\b(tonnes?|tons|million fish|guidance|harvest (cut|volume|forecast)|mass mortality|'
                          r'die-?off|algal bloom|jellyfish|fish deaths?|smolt deaths?)\b', re.I)


def load(name, default=None):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return default
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def now():
    return dt.datetime.now(dt.timezone.utc)


def key_of(title):
    return hashlib.sha1(re.sub(r'\W+', ' ', title.lower()).strip().encode('utf-8')).hexdigest()[:12]


def fmt(v, d=2):
    return f'{v:,.{d}f}'


# ---------------------------------------------------------------- supply (news)

def candidates(since):
    """Titres recents : sujets du jour (un sujet = plusieurs articles) et veille mortalite."""
    out = {}
    for s in (load('stories.json', {}) or {}).get('stories', []):
        arts = [a for a in s.get('arts', []) if a.get('date', '') >= since]
        if not arts:
            continue
        a = arts[0]
        out.setdefault(key_of(s['title']), {'title': s['title'], 'basin': s.get('basin'), 'date': max(x['date'] for x in arts),
                                            'source': a.get('source'), 'url': a.get('url'), 'n': len(s.get('arts', []))})
    for n in (load('events.json', {}) or {}).get('news', []):
        if n.get('date', '') < since:
            continue
        b = (n.get('basins') or [None])[0]
        out.setdefault(key_of(n['title']), {'title': n['title'], 'basin': b, 'date': n['date'], 'source': n.get('source'),
                                            'url': n.get('url'), 'n': 1, 'lang': n.get('lang')})
    return out


def ask_claude(items, already, key):
    payload = {'headlines': [{'k': k, 'title': c['title'], 'basin_guess': c.get('basin'), 'source': c.get('source'),
                              'date': c['date'], 'articles': c['n']} for k, c in items],
               'already_alerted': already}
    body = {'model': MODEL, 'max_tokens': 4000, 'system': PROMPT,
            'messages': [{'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]}
    req = urllib.request.Request('https://api.anthropic.com/v1/messages', data=json.dumps(body).encode('utf-8'),
                                 headers={'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    try:
        rep = json.loads(urllib.request.urlopen(req, timeout=120).read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode('utf-8')).get('error', {}).get('message', '')
        except Exception:  # noqa: BLE001
            msg = ''
        raise RuntimeError(f'HTTP {e.code}: {msg[:200]}') from None
    claude_budget.record('alerts', MODEL, rep.get('usage'))
    txt = ''.join(b.get('text', '') for b in rep.get('content', []) if b.get('type') == 'text').strip()
    txt = re.sub(r'^```(json)?|```$', '', txt.strip()).strip()
    a, b = txt.find('['), txt.rfind(']')
    try:
        out = json.loads(txt[a:b + 1]) if a >= 0 and b > a else []
    except ValueError:
        raise RuntimeError(f'unreadable answer ({rep.get("stop_reason")}): {txt[:300]}') from None
    print(f'  Claude: {len(items)} headlines -> {len(out)} alert(s), stop {rep.get("stop_reason")}')
    return out


def by_rules(items):
    """Sans Claude : un titre anglais avec un mot d'offre ; un titre = une alerte."""
    out = []
    for k, c in items:
        if c.get('lang', 'en') == 'en' and SUPPLY_WORDS.search(c['title']):
            out.append({'items': [k], 'basin': c.get('basin'), 'title': c['title'][:90], 'body': ''})
    return out


def supply_alerts(state, recent_titles):
    since = (now() - dt.timedelta(days=3)).date().isoformat()
    cand = candidates(since)
    judged = set(state.get('judged', []))
    new = [(k, c) for k, c in cand.items() if k not in judged]
    if not new:
        return [], 'no new headline'
    key = os.environ.get('ANTHROPIC_API_KEY')
    method = 'rules'
    picks = []
    batch = new[:160]
    if key and claude_budget.allowed():
        try:
            for i in range(0, len(batch), 40):   # 40 titres par appel : reponse courte, jamais coupee
                picks += ask_claude(batch[i:i + 40], recent_titles + [p.get('title', '') for p in picks], key)
            method = MODEL
        except Exception as ex:  # noqa: BLE001
            print('Claude failed, rules instead:', ex)
            picks = by_rules(batch)
    else:
        picks = by_rules(batch)
    state['judged'] = (state.get('judged', []) + [k for k, _ in batch])[-600:]
    out = []
    for p in picks:
        ks = [k for k in p.get('items', []) if k in cand]
        if not ks or not p.get('title'):
            continue
        first = sorted((cand[k] for k in ks), key=lambda c: (c.get('lang', 'en') != 'en', 'news.google' in (c.get('url') or '')))[0]
        basin = p.get('basin') if p.get('basin') in NAMES else first.get('basin')
        n = sum(cand[k]['n'] for k in ks)
        out.append({'id': 'supply-' + key_of(p['title']), 'cat': 'supply', 'basin': basin,
                    'title': (f"{NAMES[basin]} · " if basin in NAMES else '') + p['title'].strip(),
                    'body': ((p.get('body') or '').strip() + (f' {n} articles.' if n > 1 else '')).strip(),
                    'url': first.get('url'), 'screen': f'news_{basin.lower()}' if basin in NAMES else 'news_all',
                    'source': first.get('source')})
    return out, f'{len(new)} new headlines, sorted by {method}'


# ---------------------------------------------------------------- prices

def price_alerts(state):
    rows = ((load('data.json', {}) or {}).get('ssb_weekly') or {}).get('rows', [])
    P = {r[0]: r[3] for r in rows if r[1] == 0 and r[3]}
    if not P:
        return []
    last = max(P)
    if state.get('price_week') == last:
        return []
    state['price_week'] = last
    y, wk = last // 100, last % 100
    p = P[last]
    prev = P.get(max([k for k in P if k < last], default=0))
    yago = P.get(last - 100)
    wow = (p / prev - 1) * 100 if prev else None
    yoy = (p / yago - 1) * 100 if yago else None
    eur = ''
    try:
        ex = load('app/no_spot.json')['headline']['extras'][0][2]   # "8.12 EUR · 54.20 DKK/kg"
        eur = ' · ' + ex.split('·')[0].strip() + '/kg'
    except Exception:  # noqa: BLE001
        pass
    flash = wow is not None and abs(wow) >= 5
    parts = [f'{wow:+.1f} % on the week' if wow is not None else None, f'{yoy:+.1f} % on a year' if yoy is not None else None]
    return [{'id': f'price-{last}', 'cat': 'prices', 'basin': 'NO', 'flash': flash,
             'title': ('Price flash · ' if flash else '') + f'Norway salmon, week {wk}: NOK {fmt(p)}/kg{eur}',
             'body': ', '.join(x for x in parts if x) + '. Fresh, all sizes, export price (SSB).',
             'screen': 'no_spot'}]


# ---------------------------------------------------------------- data updates and brief

def data_alerts(state):
    seen = state.setdefault('data_to', {})
    out = []
    for sid, name in WATCHED.items():
        v = load(f'app/{sid}.json')
        if not v:
            continue
        to = (v.get('meta') or {}).get('data_to')
        if not to or seen.get(sid) == to:
            continue
        if sid in seen:
            h = v.get('headline') or {}
            body = h.get('label') or ''
            if h.get('value') is not None:
                body += f": {h['value']}" + (f" ({h['change']:+.1f} % on a year)" if isinstance(h.get('change'), (int, float)) else '')
            out.append({'id': f'data-{sid}-{key_of(to)}', 'cat': 'data', 'title': f'New data · {name} ({to})',
                        'body': body[:180], 'screen': sid})
        seen[sid] = to
    return out


def growth_alerts(state):
    """Norvege, ce qui fait les gros poissons (data/growth_watch.json) : un message a chaque registre (croissance contre
    2019-2025, tonnes contre nombre de poissons, mortalite des 3 kg+), « flash » si la croissance repasse sous +5 % ou si la
    mortalite des gros repasse au-dessus de sa moyenne 2019-2025 des memes mois ; et une alerte quand une part notable des 3 kg+ est dans une mer
    trop froide (< 6 degres) ou trop chaude (> 14 degres), au plus une fois par mois."""
    W = load('growth_watch.json')
    if not W or not W.get('growth') or not W.get('months'):
        return []
    out = []
    reg = W['meta']['register']
    g, m = W['growth'][-1], W['months'][-1]
    if state.get('growth_register') != reg:
        first = 'growth_register' not in state
        state['growth_register'] = reg
        l3 = [x for x in W['growth'][-3:] if x.get('big_mort') is not None and x.get('big_mort_2019_2025') is not None]
        mort = sum(x['big_mort'] for x in l3) / len(l3) if l3 else None
        usual = sum(x['big_mort_2019_2025'] for x in l3) / len(l3) if l3 else None
        slow, sick = g['vs_normal'] < 5, mort is not None and mort > usual      # mortalite des gros au-dessus de la normale de saison
        if not first:
            title = ('Growth back near normal · ' if slow else 'Big fish dying more · ' if sick else '') + f"Norway register {g['label']}: growth {g['vs_normal']:+.0f} % against 2019–2025"
            body = (f"TGC {g['tgc']:.2f} against {g['tgc_2019_2025']:.2f}. Harvest {m['kt_chg']:+.0f} % in tonnes, {m['fish_chg']:+.0f} % in fish, {m['w']:.2f} kg gutted ({m['w_chg']:+.0f} %)."
                    + (f" Fish of 3 kg+ lose {mort:.1f} % a month ({usual:.1f} % usual)." if mort is not None else ''))
            out.append({'id': f'growth-{reg}', 'cat': 'supply', 'basin': 'NO', 'flash': slow or sick, 'title': title[:90], 'body': body[:180], 'screen': 'no_gen'})
    wk = W.get('week') or {}
    month = dt.date.today().strftime('%Y%m')
    for key, cur, ly, word, thr in (('cold', wk.get('cold_pct'), wk.get('cold_pct_ly'), 'below', W['meta']['cold_c']), ('hot', wk.get('hot_pct'), wk.get('hot_pct_ly'), 'above', W['meta']['hot_c'])):
        if cur is None or cur < 20 or cur - (ly or 0) < 10 or state.get(f'growth_{key}') == month:
            continue
        state[f'growth_{key}'] = month
        out.append({'id': f'growth-{key}-{month}', 'cat': 'supply', 'basin': 'NO', 'flash': True,
                    'title': f"Norway: {cur:.0f} % of big fish in a sea {word} {thr:g} °C",
                    'body': f"Week {wk['week']}: {cur:.0f} % of the 3 kg+ stock against {ly or 0:.0f} % a year earlier. Past that threshold big fish have grown at least 10 % less: fewer 6 kg+ ahead.",
                    'screen': 'no_gen'})
    return out


def market_alerts(state):
    """Marche mondial (data/market_balance.json) : un message quand un marche passe en « shortage » (moins de volume, prix en
    hausse) et quand la tendance de prix de l'Europe ou des Etats-Unis change de sens. Une fois par mois de donnees."""
    M = load('market_balance.json')
    if not M:
        return []
    out, to = [], M['meta']['to']
    seen = state.setdefault('market', {})
    first = not seen
    for m in M['markets']:
        key = 'read_' + m['name']
        if seen.get(key) != m['reading'] and m['reading'] == 'shortage' and not first:
            out.append({'id': f"market-{m['name']}-{to}", 'cat': 'supply', 'basin': 'WORLD', 'flash': True, 'screen': 'balance',
                        'title': f"{m['name']}: shortage ({M['meta']['months']})",
                        'body': f"Volume {m['vol']:+.0f} % and price {m['price']:+.0f} % in euros against a year earlier. " + ', '.join(f"{o['origin']} {o['vol']:+.0f} %" for o in m['origins'][:3]) + '.'})
        seen[key] = m['reading']
    bf = M.get('big_fish') or {}
    c3 = bf.get('china_3m')
    if c3 is not None:                       # sous +10 %, la Chine n'absorbe plus le surplus de gros poisson norvegien
        low = c3 < 10
        if low and not seen.get('china_low') and not first:
            sc = (bf.get('scenarios') or [{}])[-1]
            out.append({'id': f"market-china-{bf.get('china_3m_to', to)}".replace(' ', ''), 'cat': 'supply', 'basin': 'NO', 'flash': True, 'screen': 'balance',
                        'title': f"China slows: {c3:+.0f} % of Norwegian salmon over three months",
                        'body': (f"Norway expects {sc['extra']:+.0f} kt of 6 kg+ in {sc['q']}: what China does not take stays in Europe." if sc else 'What China does not take stays in Europe.')})
        seen['china_low'] = low
    for key, lab, blk in (('eu', 'Europe', M['europe']), ('us', 'United States', M['usa'])):
        if seen.get('dir_' + key) != blk['direction'] and not first:
            out.append({'id': f"market-dir-{key}-{to}-{blk['direction'].replace(' ', '')}", 'cat': 'prices', 'basin': 'WORLD', 'flash': blk['direction'] in ('up', 'down'), 'screen': 'balance',
                        'title': f"{lab}: price lean now {blk['direction']} (was {seen.get('dir_' + key)})",
                        'body': '; '.join(f"{s['name']}: {s['value']}" for s in blk['signals'][:2])[:180]})
        seen['dir_' + key] = blk['direction']
    return out


def brief_alerts(state):
    b = load('basin_briefs.json', {}) or {}
    gen = (b.get('meta') or {}).get('generated', '')[:10]
    if not gen or not b.get('basins') or state.get('brief_date') == gen:
        return []
    state['brief_date'] = gen
    names = ', '.join(NAMES.get(c, c) for c in b['basins'])
    return [{'id': f'brief-{gen}', 'cat': 'brief', 'title': 'Weekly brief · where things stand',
             'body': f'This week\'s analysis for {names}, written by Claude from the figures and news in the app.',
             'screen': 'news_no'}]


def main():
    old = load('alerts.json', {}) or {}
    state = old.get('state', {})
    alerts = old.get('alerts', [])
    ids = {a['id'] for a in alerts}
    recent = [a['title'] for a in alerts if a['cat'] == 'supply'][:20]
    sup, how = supply_alerts(state, recent)
    new = [a for a in sup + price_alerts(state) + data_alerts(state) + growth_alerts(state) + market_alerts(state) + brief_alerts(state) if a['id'] not in ids]
    stamp = now().replace(microsecond=0).isoformat().replace('+00:00', 'Z')
    for a in new:
        a['date'] = stamp
    cutoff = (now() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    alerts = [{k: v for k, v in a.items() if v not in (None, '')} for a in new] + [a for a in alerts if a.get('date', '') >= cutoff]
    out = {'meta': {'generated': stamp, 'supply': how,
                    'note': 'Alerts for the iPhone app notifications. Categories: supply, prices, data, brief. '
                            'The app shows only the categories switched on in its settings. Newest first.'},
           'alerts': alerts[:80], 'state': state}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f'{len(new)} new alert(s); supply: {how}')
    for a in new:
        print(' ', a['cat'], '|', a['title'], '|', a.get('body', ''))


if __name__ == '__main__':
    main()
