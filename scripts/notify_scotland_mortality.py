"""Notification ntfy quand Salmon Scotland publie un nouveau mois de mortalite par ferme.

A lancer apres build_scotland_mortality.py et AVANT le commit : compare le dernier mois de
data/scotland_mortality.json a celui de la version deja commitee (git show HEAD:...). S'il y a un
mois de plus, envoie sur le sujet ntfy (secret NTFY_TOPIC) un resume des fermes en hausse ; un appui
sur la notification ouvre la page Scotland > Mortality du tableau de bord.
NTFY_TEST=1 force l'envoi (marque [TEST]) ; NTFY_DRY_RUN=1 affiche sans envoyer.
"""
import json
import os
import subprocess
import sys
import urllib.request

PAGE = "https://emileviardotfo.github.io/saumon/docs/production.html?sc=mort#scotland"
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
F = "data/scotland_mortality.json"


def main():
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    test, dry = bool(os.environ.get("NTFY_TEST")), bool(os.environ.get("NTFY_DRY_RUN"))
    if not topic and not dry:
        print("NTFY_TOPIC absent : pas de notification."); return 0
    d = json.load(open(F, encoding="utf-8"))
    ks = sorted(d["months"])
    last = ks[-1]
    try:
        old = json.loads(subprocess.run(["git", "show", "HEAD:" + F], capture_output=True, text=True, check=True).stdout)
        old_last = max(old["months"])
    except Exception:
        old_last = None
    if not test and not dry and (old_last is None or last <= old_last):
        print(f"Pas de nouveau mois (dernier : {last})."); return 0
    prev = ks[-2] if len(ks) > 1 else None
    A = {(x["co"], x["farm"]): x for x in d["months"][last]["farms"]}
    B = {(x["co"], x["farm"]): x for x in d["months"][prev]["farms"]} if prev else {}
    stocked = {}
    for k in ks:
        for x in d["months"][k]["farms"]:
            if (x.get("st") or "").startswith("stock"):
                stocked[(x["co"], x["farm"])] = k
    rows = []
    for key, x in A.items():
        if x.get("m") is None:
            continue
        p = (B.get(key) or {}).get("m")
        rows.append((x["m"] - p if p is not None else None, x["m"], p, key, x))
    up = sorted([r for r in rows if r[0] is not None and r[0] >= 1], key=lambda r: -r[0])
    over5 = sum(1 for r in rows if r[1] >= 5); over10 = sum(1 for r in rows if r[1] >= 10)
    emptied = [x for x in d["months"][last]["farms"] if (x.get("st") or "").startswith("empt")]
    ind = d["months"][last].get("industry"); indp = d["months"][prev].get("industry") if prev else None
    m = MONTHS[int(last[4:]) - 1]
    titre = f"Scotland mortality by farm: {m} {last[:4]} out"
    if test:
        titre = "[TEST] " + titre
    lines = []
    if isinstance(ind, (int, float)):
        lines.append(f"Industry {ind} %" + (f" (previous month {indp} %)" if isinstance(indp, (int, float)) else ""))
    lines.append(f"{over5} farms at 5 % or more, {over10} at 10 % or more; {len(up)} farms up a point or more, {len(emptied)} emptied")
    for dlt, mm, p, (co, farm), x in up[:6]:
        st = stocked.get((co, farm))
        lines.append(f"{farm} ({co}): {p} -> {mm} %" + (f", stocked {MONTHS[int(st[4:]) - 1][:3]} {st[:4]}" if st else "") + (f", {x['cause']}" if x.get("cause") else ""))
    corps = "\n".join(lines)
    if dry:
        print(titre); print(corps); print(PAGE); return 0
    req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=corps.encode("utf-8"), method="POST",
                                 headers={"Title": titre, "Tags": "fish", "Click": PAGE, "Actions": f"view, Farm by farm, {PAGE}"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        print(f"Notification envoyee ({resp.status}) : {titre}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
