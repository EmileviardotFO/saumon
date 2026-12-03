"""Sonde : lance build_chile_barrios.py et garde le JSON dans sonde_out/."""
import os, shutil, subprocess, sys
r = subprocess.run([sys.executable, 'scripts/build_chile_barrios.py']); 
if os.path.exists('data/chile_barrios.json'): shutil.copy('data/chile_barrios.json', 'sonde_out/chile_barrios.json')
sys.exit(r.returncode)
