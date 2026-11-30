"""Teste la partie Allemagne (GENESIS, jeton DESTATIS_TOKEN) de update_national_imports.py."""
import os, sys, json
sys.path.insert(0, 'scripts')
import update_national_imports as u
print('jeton present :', bool(os.environ.get('DESTATIS_TOKEN', '').strip()), 'longueur', len(os.environ.get('DESTATIS_TOKEN', '').strip()))
rows = u.germany()
print('lignes', len(rows), 'dernier mois', max((r[0] for r in rows), default=None))
for r in sorted(rows)[-12:]:
    print(r)
json.dump(rows, open('sonde_out/germany.json', 'w'))
