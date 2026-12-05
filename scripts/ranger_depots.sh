#!/usr/bin/env bash
# Range les fichiers deposes dans un mauvais dossier par l'interface web de GitHub :
#   - dossiers correctif_* / maj_onglets_* / maj_cartes_* / onglet_* a la racine -> leur contenu va dans
#     scripts/, farming/, data/, docs/ ;
#   - dossiers en double (scripts/scripts, data/data...) -> remis a plat ;
#   - maj_australie.py et ingest_bc.py deposes dans scripts/ -> farming/scripts/ (la version deposee fait foi).
# Commit et push seulement si quelque chose a bouge. Appele en premiere etape par les workflows de mise a jour.
#
#     bash scripts/ranger_depots.sh
set -e
moved=""
for d in correctif_* maj_onglets_* maj_cartes_* onglet_*; do
  [ -d "$d" ] || continue
  for sub in scripts farming data docs; do
    if [ -d "$d/$sub" ]; then mkdir -p "$sub"; cp -R "$d/$sub/." "$sub/"; fi
  done
  git rm -r -q "$d"; moved="$moved $d"
done
for sub in scripts farming data docs; do
  if [ -d "$sub/$sub" ]; then cp -R "$sub/$sub/." "$sub/"; git rm -r -q "$sub/$sub"; moved="$moved $sub/$sub"; fi
done
# scripts propres a farming/ deposes par erreur dans scripts/ : remis a leur place (la version deposee fait foi)
for f in maj_australie.py ingest_bc.py; do
  if [ -f "scripts/$f" ]; then mkdir -p farming/scripts; cp "scripts/$f" "farming/scripts/$f"; git rm -q "scripts/$f"; moved="$moved scripts/$f"; fi
done
if [ -n "$moved" ]; then
  git config user.name "github-actions"; git config user.email "actions@github.com"
  git add -A -- $(ls -d scripts farming data docs 2>/dev/null)
  git commit -q -m "Rangement des fichiers deposes :$moved"
  git push
  echo "Ranges :$moved"
else
  echo "Rien a ranger."
fi
