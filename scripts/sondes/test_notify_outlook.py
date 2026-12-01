"""Envoie la notification « Harvest outlook » en mode test (marquee [TEST]) pour voir son rendu sur le telephone."""
import os, subprocess
os.environ['NTFY_TEST'] = '1'
os.environ.setdefault('NTFY_TOPIC', os.environ.get('NTFY_TOPIC', ''))
subprocess.run(['python3', 'scripts/notify_scotland_outlook.py'], check=False)
