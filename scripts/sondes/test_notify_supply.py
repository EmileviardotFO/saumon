"""Envoie la notification du supply outlook general en mode test."""
import os, subprocess
os.environ['NTFY_TEST'] = '1'
subprocess.run(['python3', 'scripts/notify_supply_outlook.py'], check=False)
