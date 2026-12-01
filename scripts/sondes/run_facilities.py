import subprocess, os
os.makedirs('sonde_out', exist_ok=True)
subprocess.run(['python3', 'scripts/build_scotland_facilities.py', '--out', 'sonde_out/scotland_facilities.json'])
import base64, gzip
print('==NI==' + base64.b64encode(gzip.compress(open('sonde_out/scotland_facilities.json', 'rb').read())).decode() + '==CF==')
