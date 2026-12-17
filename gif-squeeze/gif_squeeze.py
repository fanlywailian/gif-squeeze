#!/usr/bin/env python3
"""gif-squeeze: shrink animated GIFs with gifsicle, by preset or down to a target size.

    gif-squeeze in.gif                      # medium preset -> in.squeezed.gif
    gif-squeeze in.gif --preset strong -o out.gif
    gif-squeeze in.gif --target 256KB       # smallest change that fits under 256 KB
    gif-squeeze in.gif --width 128 --target 256KB   # Discord emoji: 128 px wide, under 256 KB
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

__version__ = "0.1.0"


@dataclass(frozen=True)
class Settings:
    lossy: int = 0          # gifsicle --lossy: 0 is off, 30 is light, 200 is heavy
    colors: int = 256       # palette size, 2 to 256
    scale: float = 1.0      # 1.0 keeps the size; 0.5 halves width and height

    def describe(self) -> str:
        parts = [f"lossy={self.lossy}"] if self.lossy else []
        if self.colors < 256:
            parts.append(f"colors={self.colors}")
        if self.scale != 1.0:
            parts.append(f"scale={self.scale:g}")
        return " ".join(parts) or "lossless"


PRESETS = {
    "light": Settings(lossy=30),
    "medium": Settings(lossy=80, colors=128),
    "strong": Settings(lossy=120, colors=64, scale=0.8),
}

# Tried in order by --target: first lossy compression, then fewer colours, then smaller frames.
# Each step costs more quality than the one before, so the first one that fits is the best one.
LADDER = [
    Settings(),
    Settings(lossy=30),
    Settings(lossy=60),
    Settings(lossy=80, colors=128),
    Settings(lossy=100, colors=128),
    Settings(lossy=100, colors=64),
    Settings(lossy=80, colors=128, scale=0.9),
    Settings(lossy=100, colors=64, scale=0.9),
    Settings(lossy=80, colors=128, scale=0.8),
    Settings(lossy=100, colors=64, scale=0.8),
    Settings(lossy=100, colors=64, scale=0.7),
    Settings(lossy=120, colors=64, scale=0.6),
    Settings(lossy=120, colors=32, scale=0.5),
    Settings(lossy=160, colors=32, scale=0.4),
]


class SqueezeError(Exception):
    pass


def parse_size(text: str) -> int:
    """'256KB' -> 262144. KB and MB are 1024-based, like the upload limits they're usually compared with."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(b|kb|k|mb|m)?\s*", text.lower())
    if not m:
        raise SqueezeError(f"can't read size {text!r}: use something like 256KB or 8MB")
    number, unit = float(m.group(1)), (m.group(2) or "b")
    return int(number * {"b": 1, "k": 1024, "kb": 1024, "m": 1024 ** 2, "mb": 1024 ** 2}[unit])


def human(size: int) -> str:
    return f"{size / 1024 ** 2:.2f} MB" if size >= 1024 ** 2 else f"{size / 1024:.0f} KB"


def gifsicle_args(settings: Settings, width: int | None = None) -> list[str]:
    args = ["-O3", "--no-warnings"]
    if settings.lossy:
        args.append(f"--lossy={settings.lossy}")
    if settings.colors < 256:
        args += ["--colors", str(settings.colors)]
    if width:
        args += ["--resize-width", str(round(width * settings.scale))]
    elif settings.scale != 1.0:
        args += ["--scale", f"{settings.scale:g}"]
    return args


def gifsicle() -> str:
    path = shutil.which("gifsicle")
    if not path:
        raise SqueezeError("gifsicle not found: install it first (brew install gifsicle / apt install gifsicle)")
    return path


def squeeze(src: Path, dst: Path, settings: Settings, width: int | None = None) -> int:
    """Write the squeezed GIF to dst and return its size in bytes."""
    cmd = [gifsicle(), *gifsicle_args(settings, width), str(src), "-o", str(dst)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        raise SqueezeError(f"gifsicle failed: {done.stderr.strip() or done.returncode}")
    return dst.stat().st_size


def squeeze_to(src: Path, dst: Path, target: int, width: int | None = None) -> tuple[Settings, int]:
    """Walk the ladder and keep the first result under target. Raises if even the last step is too big."""
    with tempfile.TemporaryDirectory() as tmp:
        trial = Path(tmp) / "trial.gif"
        smallest = None
        for settings in LADDER:
            size = squeeze(src, trial, settings, width)
            smallest = size if smallest is None else min(smallest, size)
            if size <= target:
                shutil.copyfile(trial, dst)
                return settings, size
    raise SqueezeError(f"can't get under {human(target)}: the smallest try was {human(smallest)}. "
                       "Trim frames or crop first, then run again.")


def default_output(src: Path) -> Path:
    return src.with_name(f"{src.stem}.squeezed.gif")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gif-squeeze", description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="default: <input>.squeezed.gif")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--preset", choices=sorted(PRESETS), default="medium")
    group.add_argument("--target", help="largest allowed size, e.g. 256KB or 8MB")
    parser.add_argument("--width", type=int, help="resize to this many pixels wide first (keeps the aspect ratio)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    src, dst = args.input, args.output or default_output(args.input)
    try:
        if not src.is_file():
            raise SqueezeError(f"no such file: {src}")
        if dst.resolve() == src.resolve():
            raise SqueezeError("output would overwrite the input; pick another -o")
        if args.target:
            settings, size = squeeze_to(src, dst, parse_size(args.target), args.width)
        else:
            settings = PRESETS[args.preset]
            size = squeeze(src, dst, settings, args.width)
    except SqueezeError as exc:
        print(f"gif-squeeze: {exc}", file=sys.stderr)
        return 2
    before = src.stat().st_size
    label = settings.describe()
    if args.width:
        label = f"width={round(args.width * settings.scale)}" + ("" if label == "lossless" else f" {label}")
    print(f"{src} {human(before)} -> {dst} {human(size)} ({label}, {100 - 100 * size / before:.0f}% smaller)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
