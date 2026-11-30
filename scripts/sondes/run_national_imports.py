"""Lance update_national_imports.py (option : pays separes par des virgules dans NI_ONLY) et renvoie le resultat dans le journal."""
import subprocess, gzip, base64, sys, os
cmd = [sys.executable, 'scripts/update_national_imports.py', '--out', 'sonde_out/national_imports.json']
subprocess.run(cmd + ['--only', 'FI,BE,ES'], check=False)
print('==NI=='); print(base64.b64encode(gzip.compress(open('sonde_out/national_imports.json', 'rb').read())).decode()); print('==/NI==')
