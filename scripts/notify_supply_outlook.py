"""Notification ntfy : supply outlook general (tous bassins). NTFY_TEST=1 force l'envoi, NTFY_DRY_RUN=1 affiche sans envoyer.
Sans ces variables, n'envoie que si le total de l'an prochain a bouge de 0,5 % ou plus depuis la version commitee."""
import base64, json, os, subprocess, urllib.request
PAGE = "https://emileviardotfo.github.io/saumon/docs/outlook.html"
F = "data/outlook_global.json"
def hdr(t):
    try:
        t.encode("ascii"); return t
    except UnicodeEncodeError:
        return "=?UTF-8?B?" + base64.b64encode(t.encode("utf-8")).decode("ascii") + "?="
def main():
    topic = os.environ.get("NTFY_TOPIC", "").strip(); test, dry = bool(os.environ.get("NTFY_TEST")), bool(os.environ.get("NTFY_DRY_RUN"))
    if not topic and not dry:
        print("NTFY_TOPIC absent."); return
    d = json.load(open(F, encoding="utf-8")); H = d["headline"]
    try:
        old = json.loads(subprocess.run(["git", "show", "HEAD:" + F], capture_output=True, text=True, check=True).stdout)
    except Exception:
        old = None
    if not test and not dry and old and abs(H["value"] / old["headline"]["value"] - 1) < 0.005:
        print("Pas de changement notable."); return
    title = f"Supply outlook · {H['value']:.0f} kt next year ({H['change']:+.1f} %)"
    if test:
        title = "[TEST] " + title
    lines = d["summary"][:2] + [d["summary"][3], d["summary"][5]]
    lines.append("By basin: " + "; ".join(f"{b['name']} {b['next']:.0f} kt ({100 * (b['next'] / b['cur'] - 1):+.1f} %)" for b in d["basins"]) + ".")
    lines.append("Watch: " + "; ".join(x[1] for x in d["drivers"][:4]) + ".")
    if old and not test:
        lines.append(f"Previous total: {old['headline']['value']:.0f} kt.")
    body = "\n".join(lines); print(title); print(body)
    if dry:
        return
    urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{topic}", data=body.encode("utf-8"), method="POST",
        headers={"Title": hdr(title), "Click": PAGE, "Tags": "fish,globe_with_meridians"}), timeout=30).read()
    print("Notification envoyee.")
if __name__ == "__main__":
    main()
