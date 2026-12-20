# Caught Red-Handed: The Guilty Cat

A one-frame cartoon for the make.fun judged-artifact image task: an orange
tabby sits bolt upright beside the coffee mug it has just knocked over,
paw still frozen in mid-air, eyes slid as far from the spill as they will
go, halo of innocence tilted, sweat drop flying — while a trail of coffee
paw prints leads straight from the puddle to its stained foot. Caption:
"I WAS FRAMED."

## How it works

`main.py` uses only the Python standard library — no PIL, no image assets,
no font files:

- A tiny raster canvas drawn at 2x supersampling (2048x2048) and
  box-downsampled to 1024x1024 for clean anti-aliased edges.
- Primitives built from scanline polygon fills, row-span ellipses,
  stamped thick lines, cubic beziers and arcs, with per-shape alpha.
- The caption is a hand-defined 5x7 bitmap font.
- PNG encoding by hand via `zlib` + `struct`.

## Run

```sh
python3 main.py                 # writes /output/entry.png
ENTRY_OUTPUT=/tmp/cat.png python3 main.py   # local test path
```

Output is a 1024x1024 PNG, well under 1 MiB.

## License

MIT — see `LICENSE`.

## make.fun

Entry for [Caught Red-Handed: The Guilty Cat](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d) on make.fun.

![make.fun bounty](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d.svg)
![rank](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/mytlyy0745/guilty-cat-20261220/rank.svg)
![reward](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/mytlyy0745/guilty-cat-20261220/reward.svg)
