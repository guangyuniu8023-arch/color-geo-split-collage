# 参数与字段说明 · color-geo-split-collage

## 固定输出规格

- **画幅与分辨率**：`1080 × 1080`（1:1 方形深色画框 `#161716` 内嵌横竖交替分屏卡）
- **帧率与默认时长**：`30 fps`，共 `450` 帧（`15.0` 秒，5 页 × 每页 `90` 帧 = `3.0` 秒硬切）
- **视频编码**：H.264（`libx264`）、`yuv420p`、`+faststart`、默认 `crf=18`
- **音频策略**：默认 `audio_mode: "reference"`（若提供 `bgm_path` 或包内存在 `assets/reference.m4a` 则混入音轨，否则输出干净无声 MP4 `-an`，严禁程序合成 BGM）
- **质检产物**：`<out>/work/qa_keyframes.png`（6 帧 2×3 联系表，仅私下验收，严禁对外发布）

## 5 页标志性纯色纸板与几何构图

1. **第 1 页**：竖版上下分屏（上图下色）· 柠檬黄 `#fff999` · 放射星芒 + 跨界四角星 + 手绘太阳涂鸦
2. **第 2 页**：横版左右分屏（左图右色）· 酸性荧光绿 `#e7ff3d` · 圆点 + 跨界半月 + 手绘爱心涂鸦
3. **第 3 页**：竖版上下分屏（上图下色）· 亮青蓝 `#69ebf8` · 五角星 + 跨界波浪花边 + 手绘星光涂鸦
4. **第 4 页**：竖版上下分屏（上色下图）· 鲜明橙 `#ff6829` · 四角星与五角星跨界镂空 + 手绘爱心涂鸦
5. **第 5 页**：横版左右分屏（左色右图）· 泡泡糖粉 `#f694bf` · 圆点 + 跨界半月 + 手绘小星涂鸦

## JSON 配置字段

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `sources` | `string[]` | 必填（兼容单图 `source`） | 1～N 张照片的沙箱相对路径；少于 5 张时自动循环并错开焦点与缩放，绝不拒收 |
| `captions` | `string[]` | 5 条默认短词 | 每页手写短句（建议每条 2～4 个英文词或 2～6 个中文字，兼容 `texts`） |
| `focuses` | `[number, number][]` | 自动轮换 | 每页照片半幅裁切焦点 `[fx, fy]`（0.0–1.0），兼容全局 `focus` |
| `colors` | `string[]` | 5 色标志色板 | 可覆盖每页纯色纸板 Hex 颜色，文字自动按背景明暗切换对比度 |
| `pages` | `object[]` | 可选 | 结构化逐页写法，每项支持 `source`、`caption`、`focus`、`color` |
| `num_pages` | `integer` | `5`（1–10） | 总页数，默认 5 页 |
| `seconds_per_page` | `number` | `3.0` | 可选单页停留时长（1.5–6.0 秒） |
| `audio_mode` | `string` | `"reference"` | `"reference"`（优先 `bgm_path`，其次参考音频，否则静音）或 `"mute"` |
| `bgm_path` | `string` | 无 | 可选本地授权音频相对路径（兼容别名 `bgm` / `audio`） |
| `crf` | `integer` | `18` | H.264 压缩质量（14–28） |

## stdout 返回结构

```json
{
  "status": "success",
  "artifact": {
    "relative_path": "outputs/geo_collage/final.mp4",
    "format": "mp4",
    "width": 1080,
    "height": 1080,
    "fps": 30,
    "frames": 450,
    "duration": 15.0,
    "pages": 5,
    "audio": "mute"
  },
  "qa": {
    "keyframes_relative_path": "outputs/geo_collage/work/qa_keyframes.png"
  },
  "checks": {
    "glyph_coverage": "ok",
    "external_network_urls": 0
  },
  "visual_review": "not_performed"
}
```

## 常见错误码与处置

- `INVALID_CONFIG`：检查 `--config-json` 是否为单行合法 JSON，英文撇号需写作 `'\''`。
- `SOURCE_MISSING` / `SOURCE_NOT_FOUND` / `INVALID_IMAGE`：确认图片已投放到沙箱工作区且路径无误。
- `MISSING_FFMPEG` / `FFMPEG_FAILED`：沙箱缺少或无法执行 `ffmpeg`，停止并如实告知用户。
