# Measured model of the site

The main cabin, annex, boathouse, terrace, decks, jetty and fence as a Blender model on the Kartverket terrain. It was measured from nine drone photos taken in 2024. The photos are not in this repository. The terrain viewer does not use this model yet, but `web/cabin.html` does: see [Walking around in it](#walking-around-in-it).

The pictures below are renders, not photos. They show the place as it looked in July 2024.

| With the main cabin | Without it |
| --- | --- |
| ![From the water, with the main cabin](renders/water-existing.jpg) | ![From the water, without the main cabin](renders/water-cleared.jpg) |
| ![From the air, with the main cabin](renders/air-existing.jpg) | ![From the air, without the main cabin](renders/air-cleared.jpg) |

![The main cabin and its terrace from the lawn](renders/lawn-existing.jpg)

## Sizes

| | Roof | Highest point above the sea |
| --- | --- | --- |
| Main cabin | 13.9 × 7.0 m | 7.0 m |
| Wing on the main cabin | 6.4 × 4.3 m | 6.6 m |
| Annex | 7.8 × 5.0 m, length from the map | 7.6 m |
| Boathouse | 6.4 × 3.9 m | 3.0 m |
| Terrace floor | | 3.3 m |

Measured sizes are good to about 2 %, or 30 cm over the length of the cabin. The model follows them to within 15 cm. Heights count from the sea level in the photos, not from NN2000. This is good enough for planning, but it is not a survey.

## What is guessed

- The annex's west end and south side.
- The main cabin's back walls, its floor level, and the ground underneath it, which shows in the pictures without the cabin.
- The windows in the main cabin's east wall, which only one photo shows.
- The seabed, the far shore and most of the trees.
- The neighbour's cabin, which is a simplified stand-in.

## Making the pictures again

This needs Blender 4.5. Run it from the top folder of the repository:

```sh
blender -b --python-exit-code 3 --python blender/build_scene.py -- \
  --variant existing --view photo-0044,photo-0036,terrace \
  --width 1920 --samples 64 --out /tmp/existing-VIEW.png --save /tmp/site.blend
```

`photo-0044` is the view from the water, `photo-0036` the one from the air and `terrace` the one from the lawn. `--variant cleared` leaves the main cabin out. `--save` also writes the finished model as a Blender file.

## The new cabin

`--variant new` replaces the main cabin with a first proposal for a new one: 12.7 × 6.8 m, 75 m² inside, three bedrooms, a low loft above them, and storage under the deck. It is a sketch to discuss, not an approved design.

- `new_cabin.json` holds the rooms, walls, doors, windows and furniture. Change it there, and both the model and the floor plan follow.
- `new_cabin.py` builds the cabin from that file.
- `--lift` sets how much higher the deck is than today's. The default is 0.25 m.
- Views for the new cabin: `arrival` from the parking, `living` inside, `storage` and `storage-inside` for the room under the deck, `rooms` and `rooms-east` from above with the roof off, `section` for a slice through the middle, and `plan`, `plan-hems` and `plan-storage` straight down.

`label_plan.py` puts names and sizes on the three floor plans, and on the slice:

```sh
blender -b --python-exit-code 3 --python blender/build_scene.py -- \
  --variant new --view plan,plan-hems,plan-storage --width 1360 --samples 48 --out /tmp/VIEW.png
uv run --no-project --with pillow --with numpy python blender/label_plan.py /tmp/plan.png /tmp/plan-hems.png /tmp/plan-storage.png /tmp/floor-plan.png

blender -b --python-exit-code 3 --python blender/build_scene.py -- \
  --variant new --view section --width 2720 --samples 64 --out /tmp/section.png
uv run --no-project --with pillow --with numpy python blender/label_plan.py /tmp/section.png /tmp/slice.png
```

The ground under the cabin and the deck is a guess in these pictures too, also in the slice.

## Walking around in it

`web/cabin.html` shows the new cabin in the browser: you can walk through the rooms, or look down into them with the roof off. The daylight is worked out in Blender and stored in the pictures, so a phone only has to show it.

```sh
blender -b --python-exit-code 3 --python blender/build_scene.py -- \
  --variant new --when 2024-07-21T16:15 --view terrace --width 320 --samples 1 --out /tmp/VIEW.png --save /tmp/new.blend
for job in cabin yard site neighbour hems rooms ground above-near above-wide trees horizon; do
  blender -b /tmp/new.blend --python-exit-code 3 --python blender/web_model.py -- --job $job --out /tmp/raw
done
uv run --no-project --with pillow --with numpy python blender/web_pack.py /tmp/raw web/public/cabin
```

`web_model.py` works out the light, one part at a time, on an NVIDIA card. With `--cpu` it uses the processor instead, which is much slower. `web_pack.py` packs the result for the page: about 30 MB for a computer and 13 MB for a phone.

The trees are built from twig and bark pictures in a separate project. Without them the scene is made with no trees.

## Credits

- Terrain: © Kartverket. See [docs/PROVENANCE.md](../docs/PROVENANCE.md).
- Building outlines, used for the scale and the length of the annex: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).
- Tree colours: adapted from measurements by Hovi, Juola and Rautiainen, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), Mendeley Data [nvgjcn5nsx](https://doi.org/10.17632/nvgjcn5nsx.1), [pwfxgzz5fj](https://doi.org/10.17632/pwfxgzz5fj.2) and [bzwd9fx45s](https://doi.org/10.17632/bzwd9fx45s.1).
