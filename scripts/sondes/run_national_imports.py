"""Lance update_national_imports.py et renvoie le resultat (gzip+base64) dans le journal."""
import subprocess, gzip, base64, sys
subprocess.run([sys.executable, 'scripts/update_national_imports.py', '--out', 'sonde_out/national_imports.json'], check=False)
print('==NI=='); print(base64.b64encode(gzip.compress(open('sonde_out/national_imports.json', 'rb').read())).decode()); print('==/NI==')
