"""Lance build_chile_feed_inputs.py et renvoie le resultat (gzip+base64) dans le journal."""
import subprocess, gzip, base64, sys
subprocess.run('sudo apt-get install -y -qq p7zip-full p7zip-rar >/dev/null 2>&1', shell=True)
subprocess.run([sys.executable, 'scripts/build_chile_feed_inputs.py', '--depuis', '2023', '--out', 'sonde_out/chile_feed_inputs.json'], check=False)
print('==CF=='); print(base64.b64encode(gzip.compress(open('sonde_out/chile_feed_inputs.json', 'rb').read())).decode()); print('==/CF==')
