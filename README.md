# color-geo-split-collage (彩色几何分屏)

In-app Agent skill: square 1:1 editorial geometric split-screen photo collage reel (`1080×1080`, 30fps, 15.0s MP4, 5 pages × 3.0s hard cuts) inside a dark matte frame (`#161716`), pairing each photograph with vivid solid paper panels (`#fff999`, `#e7ff3d`, `#69ebf8`, `#ff6829`, `#f694bf`), 3× supersampled boundary-crossing star/circle/half-moon/scallop cutouts, playful hand-drawn doodles, and auto-contrasted handwritten captions.

- **Effect ID**: `a01`
- **Output**: MP4 `1080×1080` · 30fps · 15.0s (450 frames)
- **In-App Compliant**: 100% offline deterministic rendering (Python stdlib + Pillow + NumPy + ffmpeg), bundled OFL fonts (`IndieFlower-Regular`, `Schoolbell-Regular`, `ZCOOLKuaiLe-Regular`), zero external APIs or runtime downloads.

## Quick Usage

See [SKILL.md](SKILL.md) for the full in-app execution contract and [references/params.md](references/params.md) for all JSON parameters.

```bash
python3 scripts/render.py --out outputs --config-json '{"sources": ["p1.jpg", "p2.jpg", "p3.jpg", "p4.jpg", "p5.jpg"], "captions": ["good mood", "soft light", "sweet cup", "high view", "slow walk"]}'
```

## License

MIT (see [LICENSE](LICENSE); bundled fonts licensed under SIL OFL 1.1 in `assets/fonts/OFL.txt`).
