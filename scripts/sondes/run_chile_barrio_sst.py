"""Sonde : lance build_chile_barrio_sst.py et garde le JSON dans sonde_out/."""
import os, shutil, subprocess, sys
r = subprocess.run([sys.executable, 'scripts/build_chile_barrio_sst.py'])
if os.path.exists('data/chile_barrio_sst.json'): shutil.copy('data/chile_barrio_sst.json', 'sonde_out/')
sys.exit(r.returncode)
