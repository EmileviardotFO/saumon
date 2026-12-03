#!/usr/bin/env python3
"""
Le raisonnement par pays de l'onglet « Big fish » de l'app, ecrit par Claude (Sonnet 5.5) a partir des faits croises
par build_big_fish_global.py : 5 et 6 kg+ par trimestre (passe et prevision), biologie, temps en mer, traitements,
stock en mer par taille, qualites, douanes.

    python3 scripts/build_big_fish_brief.py      -> data/big_fish_briefs.json

Une fois par semaine (workflow maj-briefs.yml), apres build_big_fish_global.py. Claude n'utilise que les faits fournis,
dit ce qui est mesure, estime ou suppose, et explique pourquoi la tendance monte ou baisse. Sans cle, ou au-dela du
plafond mensuel (claude_budget.py), rien n'est ecrit et l'app garde le texte par regles.

Cout : 6 appels d'environ 3 000 tokens en entree et 500 en sortie, soit environ 0,06 $ par semaine au tarif Sonnet 5.5.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claude_budget  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'data', 'big_fish_global.json')
OUT = os.path.join(ROOT, 'data', 'big_fish_briefs.json')
MODEL = os.environ.get('BRIEF_MODEL', 'claude-sonnet-5-5')

PROMPT = """You write the country note of a "big fish" page (salmon of 5 kg and 6 kg gutted and more) read on a phone by
salmon buyers and sellers. You get, for one country: tonnes of 6 kg+ and 5 kg+ by quarter (past, then forecast quarters),
yearly totals, how the figures are made, how reliable they are (measured, estimated, rough or theoretical), and facts on
biology, time at sea, treatments, fish at sea by size, grades or customs.

Write 4 to 6 points that REASON: what the trend is, then why, by crossing the facts (for example fewer fish above 5 kg at
sea now means fewer 6 kg+ next quarter; shorter time at sea means lighter fish; a cold winter sea means little growth).
Say what could change the forecast. Say plainly when the data do not support a common belief.

Rules:
- Use ONLY the facts given. Never invent a figure, a cause or a company fact.
- Each point: a short label, a colon, then at most two short sentences (under 45 words). Plain English, no jargon;
  explain a technical word in a few words the first time (TGC = growth per degree-day).
- Give figures with their unit and period. Say "estimated", "measured" or "assumed" where it matters.
- If the reliability is "theoretical", the first point says so plainly: no size statistics exist, the figures are modelled,
  and which assumption sets the level. Never present a modelled weight or share as a measurement; reason on direction.
- No advice, no adjectives of opinion, no "significant".
- Answer with a JSON array of strings only: start with [ and write nothing before or after it. No preamble, no notes."""


def call(payload, key):
    body = {'model': MODEL, 'max_tokens': 5000, 'system': PROMPT,
            'messages': [{'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]}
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
    claude_budget.record('big_fish_brief', MODEL, rep.get('usage'))
    txt = ''.join(b.get('text', '') for b in rep.get('content', []) if b.get('type') == 'text').strip()
    u = rep.get('usage') or {}
    print(f"  {rep.get('stop_reason')}, {u.get('input_tokens')} in, {u.get('output_tokens')} out, starts: {txt[:80]!r}")
    a, b = txt.find('['), txt.rfind(']')
    try:
        pts = json.loads(txt[a:b + 1]) if a >= 0 and b > a else []
    except ValueError:
        pts = []
    if not pts:      # reponse coupee ou entouree de texte : on garde les chaines completes
        pts = [json.loads(m) for m in re.findall(r'"(?:[^"\\]|\\.){40,}"', txt[max(a, 0):])]
    return [str(p).strip() for p in pts if str(p).strip()][:6]


def main():
    key = os.environ.get('ANTHROPIC_API_KEY')
    if not key:
        print('no ANTHROPIC_API_KEY: nothing written')
        return
    if not claude_budget.allowed():
        return
    with open(SRC, encoding='utf-8') as f:
        G = json.load(f)
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding='utf-8') as f:
            old = json.load(f)
    out = {'meta': {'generated': dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'), 'model': MODEL},
           'countries': dict(old.get('countries') or {}), 'errors': {}}
    for c in G['countries']:
        qs = sorted(c['q6'])[-10:]
        payload = {'country': c['name'], 'reliability': c['quality'], 'how_the_figures_are_made': c['method'],
                   'unit': 'thousand tonnes gutted',
                   'by_quarter': {q: {'6kg_plus': c['q6'][q], '5kg_plus': c['q5'].get(q), 'harvest_all_sizes': c['harvest'].get(q),
                                      'forecast': q in c['forecast']} for q in qs},
                   'by_year_6kg_plus': c['years6'], 'by_year_5kg_plus': c['years5'],
                   'year_note': G['meta']['note'], 'facts': c['facts']}
        try:
            pts = call(payload, key)
            if pts:
                out['countries'][c['id']] = {'points': pts, 'date': dt.date.today().isoformat()}
            print(c['id'], len(pts), 'points')
        except Exception as ex:  # noqa: BLE001
            out['errors'][c['id']] = str(ex)[:200]
            print(c['id'], 'error', ex)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
