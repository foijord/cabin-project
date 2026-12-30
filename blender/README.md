# Measured model of the site

The main cabin, annex, boathouse, terrace, decks, jetty and fence as a Blender model on the Kartverket terrain. It was measured from nine drone photos taken in 2024. The photos are not in this repository, and the web viewer does not use this model yet.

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

The trees are built from twig and bark pictures in a separate project. Without them the scene is made with no trees.

## Credits

- Terrain: © Kartverket. See [docs/PROVENANCE.md](../docs/PROVENANCE.md).
- Building outlines, used for the scale and the length of the annex: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).
- Tree colours: adapted from measurements by Hovi, Juola and Rautiainen, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), Mendeley Data [nvgjcn5nsx](https://doi.org/10.17632/nvgjcn5nsx.1), [pwfxgzz5fj](https://doi.org/10.17632/pwfxgzz5fj.2) and [bzwd9fx45s](https://doi.org/10.17632/bzwd9fx45s.1).
