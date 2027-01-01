#!/bin/bash
# Makes everything the page cabin.html shows from the model, one Blender at a time: the place today, the groundwork and the new cabin.
#
#   blender/bake.sh DIR                       everything, the better part of an hour on a fast NVIDIA card
#   blender/bake.sh DIR scenes lists new:yard only these steps, for instance after a small change; scene:dig is one scene alone
#
# DIR keeps the raw files (about 2 GB) between runs. `outdoors` is short for all that a change of the ground, the deck or the
# garden needs; the rooms, the pictures of the trees and the land across the bay are left as they are. `across` is short for that land, which only
# changes with surroundings.npz or surroundings.py. Afterwards web_pack.py makes the files for the page.
cd "$(dirname "$0")/.." || exit 1
D=$(realpath -m "$1"); shift; mkdir -p "$D/raw"
exec 9> "$D/busy"; flock -n 9 || { echo "another bake is working in $D"; exit 1; } # two at once would write to the same files
OUTDOORS="scenes lists new:ground today:ground dig:ground new:cover today:cover dig:cover new:stand today:stand dig:stand dig:pit today:house new:place new:site new:yard today:above-near dig:above-near new:above-near new:above-wide"
ACROSS="new:far new:far-wide new:far-trees new:horizon"
[ $# = 0 ] && set -- $OUTDOORS $ACROSS new:cabin new:rooms new:hems new:neighbour new:trees new:plants
failed=0
run() { # NAME LOG COMMAND...   the time is for a card that other programs use as well: then the cabin takes the better part of an hour
  local name=$1 log=$2; shift 2
  if timeout 5400 "$@" > "$log" 2>&1; then echo "$(date +%T) $name"; else echo "$(date +%T) $name FAILED, see $log"; grep -aE "Error|line [0-9]+, in" "$log" | tail -4; failed=1; fi
}
scene() { run "scene $1" "$D/scene-$1.log" blender -b --python-exit-code 3 --python blender/build_scene.py -- --variant "$2" --when 2024-07-21T16:15 --view terrace --width 320 --samples 1 --out "$D/$1-VIEW.png" --save "$D/$1.blend"; }
job() { run "$1 $2" "$D/raw-$1-$2.log" blender -b "$D/$1.blend" --python-exit-code 3 --python blender/web_model.py -- --stage "$1" --job "$2" --out "$D/raw"; }
steps=" $* "; steps=${steps// outdoors / $OUTDOORS }; steps=${steps// across / $ACROSS }
for step in $steps; do
  case $step in
    scenes) scene new new; scene today existing; scene dig dig;;
    scene:new|scene:dig) scene "${step#*:}" "${step#*:}";;
    scene:today) scene today existing;;
    lists) rm -f "$D"/raw/list-*.json; for stage in new today dig; do job $stage list; done;;
    *:*) job "${step%%:*}" "${step##*:}";;
    *) echo "no such step: $step"; failed=1;;
  esac
done
exit $failed
