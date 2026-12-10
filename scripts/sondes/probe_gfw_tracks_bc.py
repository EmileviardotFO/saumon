"""Lance probe_gfw_tracks.py pour la zone 'bc' (voir la docstring de ce script)."""
import os, runpy, pathlib
os.environ['TRACK_ZONE'] = 'bc'
runpy.run_path(str(pathlib.Path(__file__).with_name('probe_gfw_tracks.py')), run_name='__main__')
