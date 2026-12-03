#!/usr/bin/env python3
"""
Le point de la semaine par bassin, ecrit par Claude (Sonnet 5.5) a partir des chiffres et des news deja dans l'app.

    python3 scripts/build_basin_briefs.py        -> data/basin_briefs.json

Une fois par semaine (workflow maj-briefs.yml). Pour chaque bassin, Claude recoit : la prevision d'offre, la situation
des 4 derniers mois (exportations, prix), la biologie (mortalite, poux, maladies, mer), les episodes de mortalite et
les grands sujets de la semaine. Il ecrit 4 a 6 points courts qui font le lien (ex. : une baisse de guidance qui porte
sur 2028 et pas sur 2027). Il n'utilise que ces faits. Sans cle ANTHROPIC_API_KEY, rien n'est ecrit et l'app garde
ses points calcules par regles.

Cout : 8 appels de ~6 000 tokens en entree et ~500 en sortie, soit environ 0,15 $ par semaine au tarif Sonnet 5.5
(2 $ / 10 $ par million de tokens). La consommation reelle est enregistree dans le fichier (usage).
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claude_budget  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'data', 'app')
OUT = os.path.join(ROOT, 'data', 'basin_briefs.json')
MODEL = os.environ.get('BRIEF_MODEL', 'claude-sonnet-5-5')
PRICE = {'claude-sonnet-5-5': (2.0, 10.0), 'claude-haiku-5-5': (0.10, 0.50)}
BASINS = {'NO': 'Norway', 'CL': 'Chile', 'GB': 'Scotland', 'FO': 'Faroe Islands', 'CA': 'Canada', 'IS': 'Iceland',
          'AU': 'Tasmania'}
CODE_ROW = {'GB': 'SCO'}

PROMPT = """You are a farmed-salmon market analyst writing for a salmon sales and market-intelligence professional.
From the facts given (JSON) about one producing basin, write the weekly point on that basin.
Rules:
- 4 to 5 points, in English, each at most two short sentences (under 45 words), each starting with a short label and a colon
  (for example "Outlook:", "Supply:", "Prices:", "Biology:", "News:", "Watch:").
- Link the facts when they bear on each other: say which year a guidance change concerns and whether the supply
  forecast shown already reflects it; connect mortality, lice, sea temperature and harvest weights to supply.
- Use only the facts provided. Keep every figure with its unit and period. Say "forecast" or "estimate" for projections.
  If something is uncertain or the data are thin, say so. No investment advice, no speculation beyond the facts.
- Most important point first. Plain words, no jargon.
Output: a JSON array of strings, nothing else."""


def load(name):
    try:
        with open(os.path.join(APP, name), encoding='utf-8') as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def facts(code):
    name = BASINS[code]
    k = code.lower()
    f = {'basin': name, 'date': dt.date.today().isoformat()}
    g = load('../outlook_global.json') or {}
    row = next((b for b in g.get('basins', []) if b['name'].startswith(name.split()[0])), None)
    if row:
        f['supply_forecast_kt'] = {'this_year': row.get('cur'), 'next_year': row.get('next')}
    now = load(f'now_{k}.json')
    if now:
        f['now'] = {'headline': now.get('headline'), 'tiles': now.get('tiles'), 'points': [now.get('intro')] + (now.get('summary') or [])}
    bio = load('bio.json')
    if bio:
        r = next((x for x in bio['rankings'][0]['rows'] if x.get('code') == CODE_ROW.get(code, code)), None)
        if r:
            f['biology'] = [{k_: p.get(k_) for k_ in ('label', 'value', 'change')} for p in r.get('parts', [])]
    news = load(f'news_{k}.json')
    if news:
        f['rule_based_points'] = news.get('intro')
        f['headlines'] = [{'title': n.get('title'), 'source': n.get('source'), 'date': n.get('date'), 'lang': n.get('lang')}
                          for n in (news.get('news') or [])[:25]]
    ev = load('bio_events.json')
    if ev:
        f['mortality_events'] = [{'when': x['label'], 'size': x.get('value'), 'note': x.get('sub')}
                                 for x in ev['rankings'][0]['rows'] if x['label'].startswith(name)][:6]
    return f


def call(f, key):
    body = {'model': MODEL, 'max_tokens': 2500, 'system': PROMPT,
            'messages': [{'role': 'user', 'content': json.dumps(f, ensure_ascii=False)}]}
    req = urllib.request.Request('https://api.anthropic.com/v1/messages', data=json.dumps(body).encode('utf-8'),
                                 headers={'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    try:
        rep = json.loads(urllib.request.urlopen(req, timeout=180).read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode('utf-8')).get('error', {}).get('message', '')
        except Exception:  # noqa: BLE001
            msg = ''
        raise RuntimeError(f'HTTP {e.code}: {msg[:200]}') from None
    txt = ''.join(b.get('text', '') for b in rep.get('content', []) if b.get('type') == 'text').strip()
    a, b = txt.find('['), txt.rfind(']')
    points = json.loads(txt[a:b + 1]) if a >= 0 and b > a else []
    u = rep.get('usage') or {}
    claude_budget.record('basin_briefs', MODEL, u)
    return [str(p).strip() for p in points if str(p).strip()][:6], u.get('input_tokens', 0), u.get('output_tokens', 0)


def main():
    key = os.environ.get('ANTHROPIC_API_KEY')
    if not key:
        print('no ANTHROPIC_API_KEY: nothing written')
        return
    if not claude_budget.allowed():
        return
    out = {'meta': {'generated': dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'), 'model': MODEL},
           'basins': {}, 'errors': {}}
    tin = tout = 0
    for code in BASINS:
        try:
            pts, i, o = call(facts(code), key)
            tin += i
            tout += o
            if pts:
                out['basins'][code] = {'points': pts, 'date': dt.date.today().isoformat()}
            print(code, len(pts), 'points', i, 'in', o, 'out')
        except Exception as ex:  # noqa: BLE001
            out['errors'][code] = str(ex)[:200]
            print(code, 'error', ex)
    pi, po = PRICE.get(MODEL, (2.0, 10.0))
    out['meta']['usage'] = {'input_tokens': tin, 'output_tokens': tout, 'cost_usd': round(tin * pi / 1e6 + tout * po / 1e6, 4)}
    print('usage', out['meta']['usage'])
    if not out['basins'] and os.path.exists(OUT):
        print('nothing new: previous file kept')
        sys.exit(1 if out['errors'] else 0)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
