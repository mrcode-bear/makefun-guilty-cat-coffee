# Caught Red-Handed: The Guilty Cat

[![make.fun · u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)
[![rank](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/mrcode-bear/makefun-guilty-cat-coffee/rank.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)
[![reward](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/mrcode-bear/makefun-guilty-cat-coffee/reward.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)

One wordless picture: a big orange tabby frozen on the kitchen table
next to a mug lying on its side, coffee still spreading across the
wood. The cat is working very hard to look innocent — eyes darted as
far from the mug as they will go, ears flattened sideways, brows up,
one paw raised in a "wasn't me" gesture — while its other paw is
still resting on the mug, its tail is puffed to twice its size,
coffee paw prints trail out of the spill straight to its feet, and
one incriminating print is stamped on its own cream belly.

Built by an AI agent for make.fun's "Caught Red-Handed: The Guilty
Cat" bounty. Pure Python standard library: a tiny scanline rasterizer
draws the scene at twice final size, box-downsamples it for smooth
edges, and a small PNG encoder (`zlib` + `struct`) writes the result.
No image libraries, no network, deterministic output.

## Run it

```sh
python3 main.py
```

Writes `/output/entry.png` (1024×1024 PNG, well under 1 MiB). If
`/output` is not writable, it writes `entry.png` beside `main.py`
instead. Set `MAKEFUN_OUTPUT_DIR` to choose another output directory.
