# Drawings of the new cabin

One command makes the whole set, 24 A3 sheets and CAD files, from the same plan file as the 3D model:

```sh
uv run drawings/make.py
```

It takes about ten seconds. The sheets are in Norwegian, because the builders and the municipality will read them.

**The set is preliminary and must not be built from.** A surveyor has to measure the plot, an engineer has to check the structure, and a responsible designer has to sign. Sheet A-00 lists what is still open.

## Changing something

The drawings are made when they are asked for, not for every change to the 3D model. `--check` is enough for those: it draws nothing.

1. Change the plan in `blender/new_cabin.json`: rooms, walls, windows, roof pitch, deck, storage, posts, the path and the steps on the east side, the slope behind the cabin, the tank room and the pipes. The note at the top of that file explains the axes.
2. Run `uv run drawings/make.py --check`. It says which rules the plan breaks and what is different from the last issue.
3. Run `uv run drawings/make.py` and look at the draft in `~/cabin-renders/drawings/draft/`.
4. When it is right, give it a number: `uv run drawings/make.py --issue "What changed, in Norwegian"`. It becomes P1, P2 and so on, in its own folder, and is never written over. The front page lists what changed since the issue before.

Something new in the plan can be in the 3D model before it is on any sheet. It is then listed in `NOT_DRAWN` in `make.py`, and nothing can be issued until it is drawn and taken off that list.

An issue is refused if a rule is broken, if texts lie on top of each other, if something is drawn outside the page, or if a CAD file is not true to size. With `--pictures` it is also refused if the 3D model does not have the sizes of the plan. `--anyway` issues a plan with broken rules, and lists them in red on the front page.

| Option | |
| --- | --- |
| `--only A-10,A-50` | just these sheets |
| `--pictures` | also four pictures of the 3D model, and measure the model against the plan. Needs Blender, and takes a few minutes |
| `CABIN_PLAN=other.json` | try another plan without touching the real one |
| `CABIN_DRAWINGS=folder` | put the result somewhere else |

## What follows the plan, and what does not

Sizes, areas, heights, door and window lists, quantities, spans, digging, coordinates and strength checks are worked out again every time.

These are set by hand in `design.py` and need a look after a large change: the beams (`BEAMS`), the pads (`EDGES`), the loads and the layers in the walls, roof and floor. The strength check says if a beam becomes too weak, but it does not choose a new one. The drains on G-50 are drawn by hand in `ground_sheets.py`. The sewers on the V sheets follow `pipes` in the plan. The sheets have room for a cabin a little longer than this one. After that the command says which sheets are too full.

## Better ground

Today's ground comes from a laser survey flown in 2013, with one height every 0.5 m, and where the ground is bare from an open surface survey made from air photos in spring 2026, with one every 0.25 m (`blender/ground_2026.npz`). Together they are good to about 0.1 m. A new survey of the plot replaces it, in both the drawings and the 3D model:

```sh
uv run blender/ground.py points.csv
uv run drawings/make.py
```

It reads text files with east, north and height on each line, DXF with points and lines, and LAS or LAZ laser files with the ground marked. Coordinates must be EUREF89 UTM 32 and heights NN2000. It says how much the new ground differs from the old, and points out measurements that look wrong. `--remove` goes back to 2013.

What to ask the surveyor for:

- points on the ground no more than 1–2 m apart where we build and 5 m on each side, closer on rock and in the slope by the road, with lines along every edge and foot of a slope
- the boundary, above all along the road, and the edge of the road
- corners, floor and ridge of the annex and the boathouse, and the corners of the deck that stays
- three or four permanent marks that the digging does not touch, with coordinates and heights
- EUREF89 UTM 32 and NN2000, as a CSV or DXF with 3D points, and how accurate it is

## The files

`design.py` works out all numbers and holds the rules. `ground_sheets.py`, `pipe_sheets.py` and `house_sheets.py` lay out the sheets, `parts.py` draws the building in plan and section, and `sheet.py` writes the PDF and the CAD files. `check_model.py` measures the roof, deck, floors, walls, openings, tank room, pipes and ground in the 3D model. `uv run --no-project --with numpy --with shapely python drawings/design.py` prints every number and rule.

G-10, G-20, G-30, G-50 and V-10 are in metres in EUREF89 UTM 32 in the CAD files. The others are in millimetres.
