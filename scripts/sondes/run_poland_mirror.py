"""Lance update_poland_mirror.py et renvoie le resultat (gzip+base64) dans le journal."""
import subprocess, gzip, base64, sys
subprocess.run([sys.executable, 'scripts/update_poland_mirror.py', '--out', 'sonde_out/poland_mirror.json'], check=False)
print('==PM=='); print(base64.b64encode(gzip.compress(open('sonde_out/poland_mirror.json', 'rb').read())).decode()); print('==/PM==')
