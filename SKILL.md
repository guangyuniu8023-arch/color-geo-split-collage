---
name: color-geo-split-collage
description: 将用户上传的 1～N 张图片或视频片段（支持图片 + 视频混传，不限数量）离线渲染为 1:1 方形「彩色几何分屏」杂志拼贴短视频（1080×1080、30fps H.264 MP4，每条素材生成 1 页默认 3.0 秒，5 套高饱和色板与几何涂鸦版式自动循环）。深炭灰画框（#161716）内横竖分屏交替，将照片或实时动态视频与柠檬黄/酸绿/亮青/鲜橙/泡泡糖粉五色纯色纸板（#fff999 / #e7ff3d / #69ebf8 / #ff6829 / #f694bf）相对拼合，叠加 3 倍超采样跨界星形/圆形/半月/波浪镂空反转、轻摇手绘小涂鸦与自适应反差手写短句。适用于高饱和潮流拼贴相册与混剪卡点短视频，不用于写实修图或静图导出。
license: "MIT"
---

# 彩色几何分屏 · Color Geo Split Collage

**看画面配贴景短词定焦点 → 投放素材与完整 Skill 包 → 执行包内唯一固定脚本 → 私下验收 6 帧质检图 → 仅发布唯一最终 `.mp4`。**

本 Skill 完全离线运行（仅依赖 Python 标准库、`Pillow`、`NumPy` 与本地 `ffmpeg`，零联网、零额外装包），将用户上传的 **1～N 条图片或视频素材**渲染为 1080×1080、30fps 的高清 H.264 `yuv420p` MP4 短视频（默认 `audio_mode: "reference"`：若提供 `bgm_path` 或包内存在参考音轨则混音，否则输出干净无声 MP4，严禁程序合成 BGM）。

- **输入规则**：**支持图片 + 视频混传**（图片 JPG/PNG/WebP 与视频 MP4/MOV/MKV/WebM/M4V 均可自由组合），**不限数量（1～N 张/段均可）**；每条素材默认生成 1 页 3.0 秒（1 条 = 3 秒，5 条 = 15 秒，N 条自动循环 5 套高饱和色板与几何涂鸦版式，绝不强制重复补页）。视频页自动解码实时动态画面（不足 3 秒平滑循环），静图页保留细腻推镜。

---

## 执行流程

1. **看图/看片构思贴景手写短词（必做）**：
   - 兼容用户上传 **1～N 条图片或视频素材**（支持纯图、纯视频或图+视频混传）。若缺少素材，请用户上传后再执行。
   - 观察每条素材的主体位置（人物五官、宠物、饮品、建筑核心），设定 `focuses` 使主体稳稳落在每页的照片/视频半幅中央。
   - **严禁照搬模板套话、编造未出现的天气或写僵硬标签**：
     - 必须依据**每一条素材**真实的色彩、物件、动作或情绪，对应撰写 N 条精炼松弛的手写短句 `captions`（每条 2～3 个英文词或 2～5 个中文字，例如 `"dusk walk"`、`"sweet cup"`、`"午后慢逛"`）；
     - 若用户明确指定文案则原样采用，确保每条短词简短轻快、不撑爆纯色面板。
   - 完整字段说明见[参数与字段说明](references/params.md)。

2. **投放素材与完整 Skill 包**：
   - 通过宿主文件投放能力，将全部用户图片/视频与本 Skill 完整目录（含 `scripts/render.py` 与 `assets/fonts/`）投放到沙箱工作区，取得真实相对路径。
   - 严禁传入素材代号、远端 URL、外部绝对路径或 `..` 跨目录路径。

3. **执行唯一固定渲染命令**：
   - 在工作区根目录（`.`）执行唯一固定命令，仅替换相对路径与单行 JSON 参数：

```text
python3 '<包相对路径>/scripts/render.py' --out '<工作区内本次输出目录>' --config-json '<本次任务的 JSON 对象>'
```

   - **单引号转义规则**：外层使用单引号包裹路径与 JSON，JSON 内部统一使用双引号；若文案含英文撇号 `'`，在 Shell 层必须转义为 `'\''`（严禁写成 `\'`）。
   - **硬性执行边界**：
     - 严禁在沙箱工作区现场编写或修改 Python/Shell/HTML 代码、另写临时 `.json` 文件、运行 `pip install`、联网下载字体或手工二次转码。
     - 本 Skill 只交付唯一 `.mp4` 视频，严禁交付交互 HTML 页面或网页卡片。

4. **按 stdout JSON 推进与私下视觉质检**：
   - 脚本退出码 `0` 时，`stdout` 输出单个 JSON，包含 `artifact.relative_path`（最终 MP4）与 `qa.keyframes_relative_path`（`work/qa_keyframes.png` 6 帧 2×3 联系表）。
   - **私下质检与发布严格隔离**：先用宿主文件查看能力**仅私下读取** `qa.keyframes_relative_path` 核验画面，切勿在质检阶段对外发布联系表。
   - **视觉验收门槛**：
     - 外圈深炭灰画框（`#161716`）干净规整，横竖分屏与五色纯色纸板（黄/酸绿/青/橙/粉）循环切换清晰；
     - 星形、圆点、半月与波浪几何镂空边缘锐利无锯齿，跨越分界线处准确实现「色板透出画面、画面嵌出色块」的反转拼贴；
     - 手绘贴纸涂鸦与手写短句轮廓干净、对比鲜明、无缺字方块、不遮挡人脸核心五官，且每页短词与对应画面高度一致；
     - 每页主体构图完整自然，无明显裁头或异常偏心。
   - 若构图焦点偏移或短句过长，全任务最多进行 **1 次**有依据的 JSON 修正（调焦或精简词数）并重跑同一命令，重新私下验收。

5. **仅发布唯一最终 `.mp4` 并收尾**：
   - 验收通过后，通过宿主媒体发布通道**仅发布唯一最终**的 `.mp4` 视频文件（`artifact.relative_path`）。
   - 若宿主工具将**读取列表与发布列表分开**，将最终 `.mp4` 相对路径同时原样填入两者，**严禁**将 `work/qa_keyframes.png` 或其他 `work/` 内部文件混入发布列表。
   - 发布完成后用简洁自然的中文告知结果，不向用户暴露沙箱路径、内部工具名或脚本文件名。

---

## 常用配置示例

```text
# 1. 图片 + 视频混传 5 页（不限数量，每条素材 1 页 3 秒，五色几何版式自动循环）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/geo_collage' --config-json '{"sources": ["inputs/clip1.mp4", "inputs/p2.jpg", "inputs/p3.jpg", "inputs/clip2.mp4", "inputs/p5.png"], "captions": ["dusk walk", "easy mood", "sweet cup", "high view", "snowy trail"]}'

# 2. 单张照片 -> 直接生成 1 页 3 秒拼贴（绝不强制重复凑页）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/geo_collage' --config-json '{"sources": ["inputs/p1.jpg"], "captions": ["sweet cup"]}'

# 3. 任意张数中文手写短句 + 自定义焦点与本地授权音频
python3 '<包相对路径>/scripts/render.py' --out 'outputs/geo_collage' --config-json '{"sources": ["inputs/p1.jpg", "inputs/v2.mp4", "inputs/p3.jpg"], "captions": ["慢步黄昏", "此刻自在", "微甜日常"], "focuses": [[0.5, 0.45], [0.5, 0.42], [0.5, 0.56]], "bgm_path": "inputs/bgm.m4a"}'
```

---

## 随包资源

- `scripts/render.py`：离线确定性 3× 超采样几何分屏拼贴渲染（支持图片与视频流式解码）及 `ffmpeg` H.264 编码脚本。
- `references/params.md`：完整 JSON 字段定义、五页色板构图规则与错误码说明。
- `assets/fonts/IndieFlower-Regular.ttf`：灵动手写英文无衬线字体。
- `assets/fonts/Schoolbell-Regular.ttf`：圆润手绘笔记英文字体。
- `assets/fonts/ZCOOLKuaiLe-Regular.ttf`：趣味手写风格简体中文离线兜底字体。
- `assets/fonts/OFL.txt`：随包字体 SIL Open Font License 1.1 授权文本。

---

## 停止准则

- 任意数量（1～N 条）的图片或视频素材均可直接渲染出片，不因张数少于 5 张或超过 10 张拒收。
- 修正达到 1 次上限后仍无法通过验收，或沙箱缺少 `ffmpeg`、媒体发布受阻时立即停止，用简洁自然的中文如实说明状态，**绝不发布缺陷视频**。
