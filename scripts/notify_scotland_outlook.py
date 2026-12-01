"""Notification ntfy quand la projection d'abattage ecossaise est revue avec un nouveau mois de mortalite.

A lancer apres build_scotland_outlook.py et AVANT le commit : compare le mois de mortalite de
data/scotland_outlook.json a celui de la version commitee. S'il a change, envoie le resume, les changements
par fermier depuis la projection precedente, et un lien direct vers la page Harvest outlook.
NTFY_TEST=1 force l'envoi (marque [TEST]) ; NTFY_DRY_RUN=1 affiche sans envoyer.
"""
import base64
import json
import os
import subprocess
import urllib.request

PAGE = "https://emileviardotfo.github.io/saumon/docs/scotland-outlook.html"
F = "data/scotland_outlook.json"
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']


def hdr(t):
    try:
        t.encode("ascii"); return t
    except UnicodeEncodeError:
        return "=?UTF-8?B?" + base64.b64encode(t.encode("utf-8")).decode("ascii") + "?="


def main():
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    test, dry = bool(os.environ.get("NTFY_TEST")), bool(os.environ.get("NTFY_DRY_RUN"))
    if not topic and not dry:
        print("NTFY_TOPIC absent : pas de notification."); return
    d = json.load(open(F, encoding="utf-8"))
    mm = d["meta"]["mortality_month"]
    try:
        old = json.loads(subprocess.run(["git", "show", "HEAD:" + F], capture_output=True, text=True, check=True).stdout)
    except Exception:
        old = None
    if not test and not dry and old and old["meta"]["mortality_month"] >= mm:
        print("Projection deja notifiee pour", mm); return
    y1 = str(d["meta"]["year"] + 1)
    F_ = d["farmers"]
    tot = sum(f["rows"][y1]["t_est"] for f in F_.values())
    lines = [d["summary"][0]]
    ch = []
    for c, f in F_.items():
        n = f["rows"][y1]["t_est"]
        o = ((old or {}).get("farmers", {}).get(c, {}).get("rows", {}).get(y1, {}) or {}).get("t_est")
        if o:
            if abs(n - o) >= 500:
                ch.append(f"{c} {y1}: {o / 1000:.1f} → {n / 1000:.1f} kt")
    lines += d["summary"][1:4]
    dn = [x for x in d.get("drivers", []) if x[0] in ("down", "timing")][:2]
    if dn:
        lines.append("Watch: " + "; ".join(x[1] for x in dn) + ".")
    lines.append("Changes since last update: " + ("; ".join(ch) if ch else "none above 0.5 kt") + ".")
    title = f"Scotland harvest outlook updated · {MONTHS[int(mm[5:]) - 1]} {mm[:4]} · {y1}: {tot / 1000:.0f} kt"
    if test:
        title = "[TEST] " + title
    body = "\n".join(lines)
    print(title); print(body)
    if dry:
        return
    req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=body.encode("utf-8"), method="POST",
                                 headers={"Title": hdr(title), "Click": PAGE, "Tags": "fish,chart_with_downwards_trend", "Priority": "default"})
    urllib.request.urlopen(req, timeout=30).read()
    print("Notification envoyee.")


if __name__ == "__main__":
    main()
