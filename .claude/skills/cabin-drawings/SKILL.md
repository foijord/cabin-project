---
name: cabin-drawings
description: Change the new cabin and make its drawings again. Use when asked to move, add or resize anything in the new cabin, its deck, storage or the ground round it, to make, update or issue the drawings (tegninger), to put in a survey or better terrain, or to update the 3D model or the walk-around page after such a change.
---

# From a change to the 3D model, and to new drawings when they are asked for

The plan is one file, `blender/new_cabin.json`. The 3D model, the web page and the drawings all read it. Never put a size in a sheet or in the model by hand: put it in the plan, or work it out in `blender/new_site.py` or `drawings/design.py`. `drawings/README.md` has all options.

**For every change**

1. **Change the plan.** x is across (plus is east), t is inland from the inside of the glass front, metres. When a wall moves, also move the room outlines, doors, furniture, windows and pipes that follow it.
2. **Check:** `uv run drawings/make.py --check` draws nothing. Every rule must be met. If the change cannot meet one, tell the user which limit and by how much before going on. Ridge and eaves have only 1 and 2 cm to spare when the storage counts.
3. **3D model:** render the views the change shows in, see `blender/README.md`, and look at them. `uv run drawings/make.py --pictures` renders the usual views and measures the model against the plan; fix every `3D model:` line. One Blender job at a time: other programs share the graphics card.
4. **The walk-around page** has to be baked again to show the change (see `blender/README.md`). It takes long, so do it for a finished round and not for every step. Ask before committing or pushing: a push to `main` updates the public page.

**Only when the user asks for drawings.** They do not want the drawings done again for every change to the 3D model.

5. **Draw:** `uv run drawings/make.py`. It names the sheets that differ from the last issue. Fix every `LOOK AT` line. New things in the plan that no sheet shows are listed in `NOT_DRAWN` in `make.py`: draw them, look at the sheets, and take them off the list. When you add something new to the plan without drawing it, put it there.
6. **Look** at those sheets as pictures: `pdftoppm -r 100 -png`. The checks find clashes and sheets that are too full, but not a drawing that is wrong.
7. **Issue,** when the user is happy: `uv run drawings/make.py --pictures --issue "Hva er endret"`, in Norwegian. Send the PDF and the CAD zip from `~/cabin-renders/drawings/P<n>/`.

**As low as possible.** The user wants the deck, the cabin and everything else as low as it can go. `lift` under `deck` is how much higher than today's boards the deck lies, and the cabin floor and the storage follow it: moving them together keeps the height limit and the hems. What stops it from going lower is the storage: its floor has to stay above a storm surge, and its yard has to drain onto the lawn. Measure heights for the user from the boards they stand on today.

The user does not want a retaining wall by the road, and the municipal plan (§ 14) allows no wall higher than 1.5 m. The ground behind the cabin is a slope (`bank` in the plan), and the pit there decides if it can be that steep. `move for a slope of 1:1.5` in the numbers says how far the cabin has to move if it cannot.

If `design.py` says a beam is too weak, choose a larger one in `BEAMS` and say so. The set stays preliminary until a surveyor, an engineer and a responsible designer have done their part.

**New ground:** `uv run blender/ground.py FILE`, then steps 2 and 3. Read what it prints: a difference of about the same size everywhere usually means the wrong height system.
