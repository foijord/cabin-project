# Measured model of the site

The main cabin, annex, boathouse, terrace, decks, jetty and fence as a Blender model on the Kartverket terrain. It was measured from nine drone photos taken in 2024. The photos are not in this repository. The terrain viewer does not use this model yet, but `web/cabin.html` does: see [Walking around in it](#walking-around-in-it).

The pictures below are renders, not photos. They show the place as it looked in 2024: the garden and the shore as in July, and the annex red with white trim, as it was painted by October. The gravelled yard behind the cabin is newer. It was read off an air photo from 2026.

| With the main cabin | Without it |
| --- | --- |
| ![From the water, with the main cabin](renders/water-existing.jpg) | ![From the water, without the main cabin](renders/water-cleared.jpg) |
| ![From the air, with the main cabin](renders/air-existing.jpg) | ![From the air, without the main cabin](renders/air-cleared.jpg) |

![The main cabin and its terrace from the lawn](renders/lawn-existing.jpg)

## Sizes

| | Roof | Highest point above the sea |
| --- | --- | --- |
| Main cabin | 13.9 × 7.0 m | 7.1 m |
| Wing on the main cabin | 6.4 × 4.3 m | 6.8 m |
| Annex | 7.8 × 5.0 m, length from the map | 7.7 m |
| Boathouse | 6.4 × 3.9 m | 3.1 m |
| Terrace, on the boards | | 3.36 m |
| Terrace, top of the raised edge | | 3.45 m |
| Floor of the front room, and of the rooms behind it | | 3.73 and 4.09 m |

Measured sizes are good to about 2 %, or 30 cm over the length of the cabin. `old_cabin.py` builds the main cabin from photos that were flattened onto each of its walls, and follows them to within a few centimetres. An air photo from 2026 agrees with where the buildings, the terrace and the jetty lie. This is good enough for planning, but it is not a survey.

Heights are in NN2000 and good to about 10 cm. They rest on the sea level at the Tregde tide gauge when the photos were taken, and on the 2013 ground on the lawn. Without the lawn they come out up to 10 cm higher. An open surface model from 2023 was not used, only compared: it agrees within 1 cm on the terrace, 7 cm on the jetty and 15 cm on the roof of the main cabin. An earlier version of the model had the buildings 10 to 15 cm too low.

Bare ground on the plot comes from an open surface survey that was made from air photos in spring 2026, with a height every 25 cm (`ground_2026.npz`): the yard behind the cabin as it is dug out now, the lawn, and the bank by the annex. The laser scan from 2013 fills in the rest. It is let down by 12 cm, for it lies that much too high against the roofs, the survey of 2026 and three stones on the lawn whose heights come from the photos. Together they are good to about 10 cm in the open, and less so at steep rock and under trees.

The shore between the terrace by the water and the lawn (`shore.npz`) was worked out from two photos taken 15 seconds apart. It has the real steps, ledges and edges of the grass, with a height every 10 cm. The stones on the beach, by the steps and along the fence are placed one by one. The smaller stones in the slope by the jetty are not.

## What is guessed

- The annex's west end, and if its window frames towards the water were painted white too.
- Most of the main cabin's front room, and the south and east side of the woodshed.
- How high the yard lies in the last metre towards the walls, where the eaves hid it from above.
- The ground under the main cabin and the terrace. The scan from 2013 shows a garden there, from before the terrace was built. It is taken to slope up from the front edge to the cabin.
- How deep the rock lies: see [The groundwork](#the-groundwork).
- The seabed.
- Across the bay: low growth, smaller trees at the edge of the woods, the kinds of the broadleaf trees, and the walls and windows of the houses, except for the yellow cabin. See [The land across the bay](#the-land-across-the-bay).
- Of the cabin next door the east side, the back and the upper part of the west wall, and the walls of the buildings behind it: see [The cabin next door](#the-cabin-next-door).

## Making the pictures again

This needs Blender 4.5. Run it from the top folder of the repository:

```sh
blender -b --python-exit-code 3 --python blender/build_scene.py -- \
  --variant existing --view photo-0044,photo-0036,terrace \
  --width 1920 --samples 64 --out /tmp/existing-VIEW.png --save /tmp/site.blend
```

`photo-0044` is the view from the water, `photo-0036` the one from the air and `terrace` the one from the lawn. `--variant cleared` leaves the main cabin out, and `--variant dig` shows the ground dug out for the new one. `--save` also writes the finished model as a Blender file.

## The cabin next door

`next_door.py` builds the cabin beside ours from the numbers in `next_door.json`: its roofs, the gable towards the sea, the terrace with its glass rails, the pergola, the stairs, the jetties and the rock in front of them. Two of the drone photos show it. Their cameras were solved again with points on both cabins, because a camera that fits ours was off by 5 to 13 cm over there. Edges of the finished model lie 2 or 3 cm from the same edges in the photos, and nine out of ten within 7 cm. Air photos from three years and the open surface model from 2026 put the cabin in the same place, to 10 cm.

Boats, furniture and everything else that comes and goes is left out. The next buildings on the headland are only a roof and plain walls each, from the surface model and the air photos, good to 20 or 30 cm. The views `next-door`, from the water, and `next-door-air` show it from closer by.

## The new cabin

`--variant new` replaces the main cabin with a first proposal for a new one: 12.7 × 6.8 m, 75 m² inside, three bedrooms, a low loft above them, and storage under the deck. A roofed place outdoors, 15 m² with a fireplace, takes over from the porch of today's cabin. It is a sketch to discuss, not an approved design. Everything lies as low as it can: the deck is level with the boards of today's terrace and the cabin floor 3 cm over it, and the storage floor is still above the highest storm surge in 200 years as the sea stands now.

| From the lawn | The living room | The roofed place outdoors |
| --- | --- | --- |
| ![The new cabin from the lawn](renders/lawn-new.jpg) | ![The living room of the new cabin](renders/living-new.jpg) | ![The roofed place outdoors, with its fireplace](renders/place-new.jpg) |

- `new_cabin.json` holds the rooms, walls, doors, windows, furniture, roof, deck, storage, the path and the steps on the east side, and the slope behind the cabin. Change it there, and the model, the floor plan and the [drawings](../drawings/README.md) follow.
- `new_cabin.py` builds the cabin from that file. What is listed under `decor` there, such as lamps, coats and firewood, is only in the 3D model: it makes the rooms look lived in and their size easy to judge. The garden table and the grill are the ones on today's terrace, and the table stands where it stands now.
- `outdoor.py` builds the roofed place outdoors by the annex, with its fireplace, from `place` in the same file. It stands parallel to the annex, in a cut in the slope behind the hot tub of today, level with the deck by the annex, and has axes of its own (`place_at()` and `in_place()` in `new_site.py`).
- `new_site.py` places the cabin on the plot, and works out the ground, the decks and the pipes round it.
- `digging.py` works out what has to be dug and blasted for it: see [The groundwork](#the-groundwork).
- `ground.py` puts a survey of the plot in place of the national ground data. See [Better ground](../drawings/README.md#better-ground).
- Views for the new cabin: `sea` and `air` show all of it from further away, `place`, `place-inside` and `place-fire` the roofed place outdoors, `arrival` is from the parking, `east-side` down the path to the steps by the tank room, `living` inside, `storage` and `storage-inside` for the room under the deck, `tank-room` and `tank-inside` for the room with the sewage tank, `pipes` for the pipes in the ground, `rooms` and `rooms-east` from above with the roof off, `section` for a slice through the middle, and `plan`, `plan-hems` and `plan-storage` straight down.

`label_plan.py` puts names and sizes on the three floor plans, on the slice, and on the pipes:

```sh
blender -b --python-exit-code 3 --python blender/build_scene.py -- \
  --variant new --view plan,plan-hems,plan-storage --width 1360 --samples 48 --out /tmp/VIEW.png
uv run --no-project --with pillow --with numpy python blender/label_plan.py /tmp/plan.png /tmp/plan-hems.png /tmp/plan-storage.png /tmp/floor-plan.png

blender -b --python-exit-code 3 --python blender/build_scene.py -- \
  --variant new --view section --width 2720 --samples 64 --out /tmp/section.png
uv run --no-project --with pillow --with numpy python blender/label_plan.py /tmp/section.png /tmp/slice.png

blender -b --python-exit-code 3 --python blender/build_scene.py -- \
  --variant new --view pipes --width 1600 --samples 64 --out /tmp/pipes.png
uv run --no-project --with pillow --with numpy python blender/label_plan.py /tmp/pipes.png /tmp/pipes-labelled.png
```

The ground under the cabin and the deck is a guess in these pictures too, also in the slice.

## The groundwork

`digging.py` works out the pit for the new cabin, and how much soil and rock has to go. The model, the page and the drawings all use it.

Nobody has looked into the ground yet. It is taken for bedrock under 20 cm of soil, with sides that stand almost upright in the rock and slope 1:1 in the soil. The numbers at the top of the file can be changed when more is known. This prints the amounts, with the trenches for the pipes:

```sh
uv run --no-project --with numpy python blender/digging.py
```

How thick the soil is makes little difference to how much goes out in all, but a lot to how much of it is rock.

![The pit for the new cabin, from the lawn](renders/lawn-dig.jpg)

## The land across the bay

What can be seen from the plot stands where it really is: the ground, the rock along the shore, about 6,400 trees measured one by one, and 381 houses. Some 5,600 smaller trees and bushes are filled in where the surveys show closed woods or open ground at their edge. So the sea views are right from wherever you stand, and things shift against each other as they should when you walk about.

- `surroundings.py` builds it from `surroundings.npz`, and `forest.py` puts up the trees. `surroundings_air.py` says how much the air lightens what is far off.
- Two scripts make that file again. The first downloads about 1 GB of open map data into a folder outside the repository and works out which land can be seen; the second measures it.

```sh
uv run --no-project --with numpy --with scipy --with rasterio --with laspy --with pyproj python scripts/fetch_surroundings.py ~/bay
uv run --no-project --with numpy --with scipy --with rasterio --with "laspy[lazrs]" --with pyproj --with pillow --with scikit-image \
  python scripts/make_surroundings.py ~/bay land houses lie trees ring write
```

| What | From | How good |
| --- | --- | --- |
| Ground under the trees, and the shoreline | National ground model, 1 m | About 0.1 m in height |
| Bare rock | Surface survey of spring 2026, 25 cm | The same, but steep faces are rounded: it is measured from above |
| Trees | Tops and crowns in the same survey | The skyline lies 0.9 m higher than in a photo from July 2024 (the middle value; 90 % within 3.4 m), part of it growth since then |
| Broadleaf trees | They were bare in 2026, so the heights of 2023 and 2013 count too | Their kinds are guessed |
| Houses | Outlines from OpenStreetMap, roofs from the survey, or from that of 2023 for the yellow cabin | Ridges good to about 0.3 m |
| Colours of ground, roofs and trees | The coloured point cloud of the same survey | `COLOURS = "by eye"` in `surroundings.py` does without them |

The two islets in front of the plot follow the laser survey that the plot itself is made from, because it sees the ground under the bushes. The stones along the water, the shrubs and the pine at the left end are measured in the one photo that looks out over the bay. Straight across stands the yellow cabin from that photo, with its roofs from the surface of 2023. By 2026 a new house stood there, which the model leaves out.

For the page, `far_model.py` makes all this small: fewer triangles where nobody sees it (`fewer.py`), one picture with the daylight in it, and the trees as flat pictures that turn towards you. Seen from the plot its ground lies within 0.06 degrees of the full model, little more than one point on the screen of a laptop (95 % of the places that lie open). `in_sight.py` works out what can show from the plot at all; the page draws the rest only when you leave it.

## Walking around in it

`web/cabin.html` shows three stages in the browser, and you can switch between them from the same spot: the cabin as it is today, the groundwork, and the new cabin. You can circle around any point from near or far, walk through the rooms, look down into them with the roof off, or see the pipes through the ground. It is made for a touchpad and for a phone: drag to turn, pinch or scroll to zoom, and double-tap a point to circle around it. `Walk` puts you on your feet: W, A, S and D walk, the mouse looks around with no button held, as in a game, and a click takes you to the dot in the middle. Esc gives the pointer back, and zooming out takes you up again. While another window is in use the page draws nothing. The daylight is worked out in Blender and stored in the pictures, so a phone only has to show it.

Pictures get coarse when you come close. There the page lays a finer grain over them, of wood, rock, crushed stone, grass or cloth (`grain.py`), and puts up tufts of grass, bilberry and heather round your feet (`plant.py`). They take their colour and their light from the ground they stand on, and grow only where the model has lawn or heath. A phone gets fewer of them, and a slow machine does without.

The sky is not a picture but a formula, which `web_pack.py` fits to Blender's sky: a compressed picture of something that smooth gets streaks. The land across the bay is made of shapes like everything else (`far_model.py`, `fewer.py` and `land.ts`): one picture holds the light on its shore and houses, two more show the rest from above, and the trees are flat pictures that turn towards you. A small picture all the way round is only there for what windows and railings mirror. Of the ground, near and far, only the squares in view are drawn (`squares.ts`), and the sky and the sea come last, where nothing else is.

```sh
blender/bake.sh ~/bake
uv run --no-project --with pillow --with numpy python blender/web_pack.py ~/bake/raw web/public/cabin
```

`bake.sh` builds the three scenes and works out the light with `web_model.py`, one part at a time, on an NVIDIA card. That takes the better part of an hour. It keeps its raw files, so after a change to the ground, the deck or the garden `blender/bake.sh ~/bake outdoors` is enough, and after a small one only the parts it touches, for instance `blender/bake.sh ~/bake scenes lists new:yard`. `web_pack.py` packs the result for the page. What belongs to one stage only is fetched when it is wanted.

The trees are built from twig and bark pictures in a separate project. Without them the scene is made with no trees.

## Credits

- Terrain, and the heights and colours of the land across the bay: © Kartverket, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [docs/PROVENANCE.md](../docs/PROVENANCE.md).
- Outlines of the houses and roads across the bay: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).
- Sea level when the photos were taken, used for the heights: © Kartverket, [Se havnivå](https://www.kartverket.no/til-sjos/se-havniva).
- Building outlines, used for the scale, the length of the annex and the buildings behind the cabin next door: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).
- The surface model from 2026, used for the heights of those buildings: © Kartverket.
- Tree colours: adapted from measurements by Hovi, Juola and Rautiainen, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), Mendeley Data [nvgjcn5nsx](https://doi.org/10.17632/nvgjcn5nsx.1), [pwfxgzz5fj](https://doi.org/10.17632/pwfxgzz5fj.2) and [bzwd9fx45s](https://doi.org/10.17632/bzwd9fx45s.1).
