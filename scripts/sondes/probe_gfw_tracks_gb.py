"""Lance probe_gfw_tracks.py pour la zone 'gb' (voir la docstring de ce script)."""
import os, runpy, pathlib
os.environ['TRACK_ZONE'] = 'gb'
runpy.run_path(str(pathlib.Path(__file__).with_name('probe_gfw_tracks.py')), run_name='__main__')
