#!/usr/bin/env python3
"""
Plafond de depense de l'API Claude pour tout le depot.

Chaque script qui appelle Claude enregistre le cout reel de chaque appel (tokens renvoyes par l'API, au tarif public)
dans son propre fichier, data/claude_usage/<script>.json, pour que deux workflows ne modifient jamais le meme fichier.
Avant d'appeler, un script demande allowed() : si le total du mois, tous scripts confondus, atteint le plafond
(8 $ par defaut, variable CLAUDE_MONTHLY_CAP_USD), il n'appelle pas et retombe sur ses regles automatiques.

    python3 scripts/claude_budget.py      -> affiche la depense du mois par script
"""
import datetime as dt
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, 'data', 'claude_usage')
# $ par million de tokens (entree, sortie), tarif public, prompts de moins de 100 000 tokens
PRICE = {'claude-sonnet-5-5': (2.0, 10.0), 'claude-haiku-5-5': (0.10, 0.50)}
CAP = float(os.environ.get('CLAUDE_MONTHLY_CAP_USD', '8'))


def _month():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m')


def cost(model, usage):
    pi, po = PRICE.get(model or '', PRICE['claude-sonnet-5-5'])   # modele inconnu : on compte au tarif le plus cher
    u = usage or {}
    return (u.get('input_tokens', 0) * pi + u.get('output_tokens', 0) * po) / 1e6


def spent(month=None):
    """Depense du mois, en $, par script."""
    month = month or _month()
    out = {}
    for p in glob.glob(os.path.join(DIR, '*.json')):
        try:
            with open(p, encoding='utf-8') as f:
                out[os.path.basename(p)[:-5]] = json.load(f).get('months', {}).get(month, {}).get('cost_usd', 0.0)
        except Exception:  # noqa: BLE001
            pass
    return out


def allowed():
    total = sum(spent().values())
    if total >= CAP:
        print(f'Claude budget: {total:.2f} $ spent this month, cap {CAP:.2f} $: no call')
        return False
    return True


def record(script, model, usage):
    """Ajoute le cout d'un appel au fichier du script. Ne leve jamais d'erreur."""
    try:
        os.makedirs(DIR, exist_ok=True)
        p = os.path.join(DIR, f'{script}.json')
        d = {}
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                d = json.load(f)
        m = d.setdefault('months', {}).setdefault(_month(), {'calls': 0, 'input_tokens': 0, 'output_tokens': 0, 'cost_usd': 0.0})
        u = usage or {}
        m['calls'] += 1
        m['input_tokens'] += u.get('input_tokens', 0)
        m['output_tokens'] += u.get('output_tokens', 0)
        m['cost_usd'] = round(m['cost_usd'] + cost(model, u), 5)
        d['months'] = dict(sorted(d['months'].items())[-12:])
        d['note'] = 'Real cost of the Claude API calls of this script, per month (public price). Cap for the whole repo: ' \
                    f'{CAP:.0f} $ a month, see scripts/claude_budget.py.'
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except Exception as ex:  # noqa: BLE001
        print('claude_budget.record failed:', ex)


if __name__ == '__main__':
    s = spent()
    for k, v in sorted(s.items()):
        print(f'{k:24s} {v:8.4f} $')
    print(f'{"total":24s} {sum(s.values()):8.4f} $  (cap {CAP:.2f} $)')
