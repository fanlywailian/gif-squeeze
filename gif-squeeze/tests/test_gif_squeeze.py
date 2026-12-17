import random
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gif_squeeze as gs  # noqa: E402

needs_gifsicle = pytest.mark.skipif(shutil.which("gifsicle") is None, reason="gifsicle not installed")


def make_gif(path: Path, size=(240, 160), frames=12) -> Path:
    """A noisy, colourful animation: the kind of GIF that compresses badly."""
    Image = pytest.importorskip("PIL.Image")
    rng = random.Random(1)
    images = []
    for f in range(frames):
        img = Image.new("RGB", size)
        px = img.load()
        for y in range(size[1]):
            for x in range(size[0]):
                px[x, y] = ((x * 3 + f * 20) % 256, (y * 5 + rng.randrange(40)) % 256, rng.randrange(256))
        images.append(img)
    images[0].save(path, save_all=True, append_images=images[1:], duration=80, loop=0)
    return path


def test_parse_size():
    assert gs.parse_size("256KB") == 262144
    assert gs.parse_size("8mb") == 8 * 1024 ** 2
    assert gs.parse_size("1.5M") == int(1.5 * 1024 ** 2)
    assert gs.parse_size("5000") == 5000
    with pytest.raises(gs.SqueezeError):
        gs.parse_size("big")


def test_gifsicle_args():
    assert gs.gifsicle_args(gs.Settings()) == ["-O3", "--no-warnings"]
    assert gs.gifsicle_args(gs.Settings(lossy=80, colors=128, scale=0.8)) == [
        "-O3", "--no-warnings", "--lossy=80", "--colors", "128", "--scale", "0.8"]
    # --width wins over --scale: the scale is applied to the requested width
    assert gs.gifsicle_args(gs.Settings(scale=0.5), width=128)[-2:] == ["--resize-width", "64"]


def test_ladder_never_grows_the_frames_back():
    scales = [s.scale for s in gs.LADDER]
    assert scales == sorted(scales, reverse=True)
    assert len(set(gs.LADDER)) == len(gs.LADDER)


@needs_gifsicle
def test_presets_shrink(tmp_path):
    src = make_gif(tmp_path / "in.gif")
    sizes = {}
    for name in ("light", "medium", "strong"):
        out = tmp_path / f"{name}.gif"
        sizes[name] = gs.squeeze(src, out, gs.PRESETS[name])
        assert out.read_bytes()[:6] in (b"GIF89a", b"GIF87a")
    assert sizes["strong"] < sizes["medium"] < sizes["light"] < src.stat().st_size


@needs_gifsicle
def test_target_fits_and_reports_the_step(tmp_path, capsys):
    src = make_gif(tmp_path / "in.gif")
    target = src.stat().st_size // 3
    code = gs.main([str(src), "--target", str(target), "-o", str(tmp_path / "out.gif")])
    assert code == 0
    assert (tmp_path / "out.gif").stat().st_size <= target
    assert "smaller" in capsys.readouterr().out


@needs_gifsicle
def test_width_resizes(tmp_path):
    src = make_gif(tmp_path / "in.gif")
    out = tmp_path / "emoji.gif"
    gs.squeeze(src, out, gs.Settings(), width=128)
    Image = pytest.importorskip("PIL.Image")
    assert Image.open(out).size == (128, round(160 * 128 / 240))


@needs_gifsicle
def test_unreachable_target_fails_clearly(tmp_path, capsys):
    src = make_gif(tmp_path / "in.gif")
    assert gs.main([str(src), "--target", "1KB"]) == 2
    assert "can't get under 1 KB" in capsys.readouterr().err
    assert not gs.default_output(src).exists()


def test_refuses_to_overwrite_input(tmp_path, capsys):
    src = tmp_path / "in.gif"
    src.write_bytes(b"GIF89a")
    assert gs.main([str(src), "-o", str(src)]) == 2
    assert "overwrite" in capsys.readouterr().err
