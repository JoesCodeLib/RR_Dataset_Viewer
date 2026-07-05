# RR Dataset Viewer

Draws what the robot will write from an arrangement CSV, so you can eyeball a set before sending it over.

Install (just needs Pillow):

```
pip install -r requirements.txt
```

Run it on one file:

```
python preview.py example/set_01_trajectory.csv
```

You get a PNG next to the CSV — every letter in the grid, boxed and labeled with its cell number and character.

Or point it at a folder to do all the sets at once (one PNG each, into `previews/`):

```
python preview.py path/to/arrangements/
```

`--out` sets where it saves, `--px` the width.

Use the `.csv`, not the `.npy` . same points, but the npy drops the letter labels so it can't tell you which letter is which.
