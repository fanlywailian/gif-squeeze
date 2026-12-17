# gif-squeeze

Shrink animated GIFs from the command line, either with a preset or down to a size limit you give it, such as Discord's 256 KB for emoji or 10 MB for uploads. It is a small wrapper around [gifsicle](https://www.lcdf.org/gifsicle/) that picks the settings for you.

```
$ gif-squeeze party.gif --width 128 --target 256KB -o party-emoji.gif
party.gif 1.34 MB -> party-emoji.gif 188 KB (width=128, 86% smaller)
```

## Install

You need Python 3.9+ and gifsicle 1.92 or newer:

```
brew install gifsicle        # macOS
sudo apt install gifsicle    # Debian / Ubuntu
```

Then, from a clone of this repository:

```
pip install .
```

Or skip installing and run the single file: `python gif_squeeze.py in.gif`.

## Use

```
gif-squeeze in.gif                           # medium preset, writes in.squeezed.gif
gif-squeeze in.gif --preset light -o out.gif
gif-squeeze in.gif --target 8MB              # the gentlest settings that fit under 8 MB
gif-squeeze in.gif --width 128 --target 256KB
```

| Preset | What it does |
|---|---|
| `light` | lossy 30 |
| `medium` | lossy 80, 128 colours |
| `strong` | lossy 120, 64 colours, 80% size |

How much each one saves depends a lot on the GIF: screen recordings with flat colours shrink much more than noisy, photographic ones. The tool prints the before and after sizes, so try `light` first.

`--width` resizes before anything else and keeps the aspect ratio. Sizes are 1024-based (`256KB` is 262,144 bytes), which matches how most upload limits are counted. The input file is never overwritten.

## How `--target` works

It runs gifsicle with a fixed ladder of settings, from mildest to strongest, and keeps the first result under the limit:

1. lossless optimisation (`-O3`)
2. lossy compression: 30, then 60
3. fewer colours: 128, then 64
4. smaller frames: 90%, 80%, 70%, 60%, 50%, 40%

The ladder goes in that order because each step usually costs more visible quality than the one before it: lossy LZW noise is hard to spot in motion, a smaller palette shows as banding, and fewer pixels lose detail everywhere. If even the last step is too big, it says so and exits with code 2 rather than writing something unwatchable. At that point, cutting frames or cropping the GIF does more than any setting.

## Tests

```
pip install ".[test]"
python -m pytest tests -q
```

## In the browser

If you'd rather not install anything, [GIFCompact](https://gifcompact.com/) does the same kind of compression in the browser, including a target-size mode. The file never leaves your computer.

## License

MIT
