# holo-card-25d · 2.5D 视差全息闪卡工坊（懒人保姆级教学）

> **[English README](README_EN.md)** · 把 5 张拆层图一键做成 **2K 60fps 2.5D 视差全息闪卡视频**、**44.1kHz 同步音效**与**手机陀螺仪交互网页**。

<p align="center">
  <img src="assets/demo_preview.gif" alt="2.5D Parallax Holo Card Demo" width="300" />
</p>

## 为什么做这个工具？

大部分用 AI 做的 2.5D 闪卡一导成 60fps 视频就会**小字全糊、抠图带黑边、而且是静音的**。核心原因有三个：
1. AI 出图通常只有 `768×1024`，直接放大再做双线性仿射 + 透视变换会**连续糊三次**；
2. 透明 PNG 直接做超分或缩放，透明区的黑色像素 `(0,0,0,0)` 会混进边缘产生**暗色毛边（dark fringe）**；
3. 半分辨率算彩虹光效会把闪点拉成糊块，且发 X / 短视频没声音少一半味儿。

这套工具把整个流程压成了 **4 个懒人命令**（甚至不装 Python 也能用网页版 30 秒出片）：
* **零黑边 4x AI 超分**：先用欧氏距离变换延展边缘颜色，再调用 `Real-ESRGAN` 分别超分 RGB 与 Alpha，把 `768×1024` 无损拉到 `3072×4096`；
* **2x ROI SSAA + Premultiplied Alpha 渲染**：全链路降采样 + 预乘透明通道 + 5 层实体烫金厚度边 + 全分辨率微米级拉丝镭射 + 亮度通道微锐化；
* **一键 Colab 同步音效**：内置现成 Notebook，免费 T4 / L4 跑开源 `MMAudio large_44k_v2` 生成 3 版 44.1kHz 无损 `.flac`，本地 `-c:v copy` 零画质损毁封装；
* **免安装单文件网页**：打开 [web/index.html](web/index.html) 导入 5 张图，直接鼠标/手机陀螺仪把玩，或点一下自动录制 10 秒 9:16 竖屏视频。

---

## 模式 A：30 秒纯零代码模式（不用装 Python）

只想快速体验或给朋友发个 10 秒竖屏卡片？

1. 下载本仓库，直接用 Chrome / Edge 双击打开 **[web/index.html](web/index.html)**。
2. 点击页面上的 **「📂 导入 5 张拆层图」**，一次性多选你的 `layer1` ~ `layer5`（或先选本仓库自带的 `examples/demo_layers/` 体验）。
3. 点击 **「🎬 录制 10 秒竖屏」**，网页会自动按首尾无缝的 8 字轨迹倾斜卡片 10 秒，结束后自动下载高清视频文件。

---

## 模式 B：5 分钟 2K 60fps 有声旗舰成片（完整懒人流程）

### 环境准备（只需做一次）
* **Python 3.10+**
* **FFmpeg**（Windows：`winget install Gyan.FFmpeg`；macOS：`brew install ffmpeg`）
* 安装 3 个轻量依赖：
  ```bash
  pip install -r requirements.txt
  ```

> Windows 用户也可以直接双击 **[quickstart_windows.bat](quickstart_windows.bat)**，自动装依赖并跑出第一条 Demo 视频。

---

### 第 1 步：准备 5 张拆层图（或先跑自带示例）

先跑自带的原创免版权示例卡，确认环境 100% 正常：
```bash
python holo_card.py demo
```
这会在 `examples/demo_layers/` 生成 5 张严格对齐的 `768×1024` 图层：

| 文件名 | 层级作用 | 格式要求 | 视差深度 |
| :--- | :--- | :--- | :--- |
| `layer1.jpg` | 远景天空 / 背景氛围 | 不透明 RGB | 最深（随倾斜反向慢移） |
| `layer2.png` | 中景地形 / 建筑 / 峡谷 | **透明背景 PNG** | 中景 |
| `layer3.png` | 核心主角 / 角色 / 物体 | **透明背景 PNG** | 居中微浮（自动投射动态立体阴影） |
| `layer4.png` | 前景特效 / 斩击 / 碎石 / 粒子 | **透明背景 PNG** | 最靠前（浮出画面） |
| `layer5.png` | 烫金卡框 + 文字 UI | **透明背景 PNG** | 锁定卡面 `z=0`（程序自动识别外轮廓） |

<details>
<summary>💡 懒人技巧：如何用 AI 生成自己的 5 张对齐拆层图？</summary>

1. 先用你顺手的生图模型（Nano Banana / Flux / Midjourney 等）生成一张 **3:4 竖版完整主图**（如 `768×1024` 或 `1024×1365`）作为参考图 `reference.jpg`。
2. 固定同一张参考图，分 5 次让图生图/修图模型单独拆出各层（保持构图 100% 不偏移）：
   * `layer1`：`Remove the character, foreground rocks, effects, and card frame completely. Keep only the distant sunset sky background cleanly filled.`
   * `layer2`：`Keep only the midground canyon/terrain on a solid pure white/green background for clean matting. Keep exact alignment.`
   * `layer3`：`Isolate only the main character cleanly on a solid background, no effects, no frame. Keep exact pose and position.`
   * `layer4`：`Isolate only the foreground energy slash, glowing sparks, and flying debris on a clean background.`
   * `layer5`：`Keep only the ornate metallic trading card frame, header, and typography, with the central art window cleanly removed.`
3. 把 `layer2` ~ `layer5` 抠成透明 PNG（任意在线抠图或本地 `rembg`），放进同一个文件夹（例如 `my_card/`）即可。
</details>

---

### 第 2 步（强烈推荐）：零黑边 AI 4x 超分

如果原图只有 `768×1024`，跑这一步能让卡面小字和线条直接跃升至印刷级清晰度：

1. 去官方页面下载便携版 [`realesrgan-ncnn-vulkan`](https://github.com/xinntao/Real-ESRGAN/releases)（约 40 MB，支持 NVIDIA / AMD / Intel Vulkan 显卡，无需装 PyTorch），解压到 `tools/realesrgan/`。
2. 一行命令自动完成 **Color-Bleed 边缘延展 + RGB/Alpha 分离 4x 超分**：
   ```bash
   python holo_card.py upscale --input examples/demo_layers
   ```
   输出自动保存到 `examples/demo_layers/hd_layers/`（4x 母带 `3072×4096`）和 `hd_layers/web/`（2x 网页轻量版 `1536×2048`）。

---

### 第 3 步：渲染 2K 60fps 无缝循环视频

```bash
# 渲染 2K QHD (1440x2560) @ 60fps 旗舰母带（自动识别 hd_layers/）
python holo_card.py render --input examples/demo_layers --preset 2k --out out/card-2k.mp4

# 或者快速出 1080p 版本（更快）
python holo_card.py render --input examples/demo_layers --preset 1080p --out out/card-1080p.mp4
```

* 支持 `--preset 720p | 1080p | 2k | 4k`、`--fps 60`、`--duration 10`、`--workers 4`。
* 默认开启 **Premultiplied Alpha + 2x ROI SSAA + 全分辨微米级镭射 + BT.709 色彩元数据**。

---

### 第 4 步（可选但巨加分）：用 Google Colab 免费配同步音效

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/edgarsi999/holo-card-25d/blob/main/colab/mmaudio_sound_studio.ipynb)

静音闪卡发 X 总少一半质感：
1. 直接点击上方 **Open in Colab** 按钮打开 **[colab/mmaudio_sound_studio.ipynb](colab/mmaudio_sound_studio.ipynb)**（无需手动下载上传笔记本）。
2. 菜单选 `代码执行程序 → 更改运行时类型 → T4 GPU（免费）或 L4 GPU`。
3. 按顺序运行第 1–5 格：上传你的 `.mp4`，一次性生成 **3 套 24-bit / 44.1kHz 无损 FLAC 音效**（金属闪卡折射 / 史诗气场 / 微距 ASMR），在网页里听完下载 zip，**立刻点击「断开连接并删除运行时」** 省额度。
4. 回到本地，一行命令**零画质损毁（`-c:v copy`）**封装进你的 2K 视频：
   ```bash
   python holo_card.py mux --video out/card-2k.mp4 --audio card_01_cinematic_foil.flac --out out/card-2k-audio.mp4
   ```

---

### 顺手导出 GitHub / 论坛预览 GIF

> **发 X / 抖音 / 小红书请直接上传 MP4！** X 对短 MP4 本身就自动无缝循环，且保留 60fps 真彩与声音；GIF 只有 256 色、无声且 15 MB 上限，会严重破坏彩虹镭射渐变。仅在 GitHub README / 文档里使用 GIF：

```bash
python holo_card.py gif --video out/card-2k.mp4 --out assets/demo_preview.gif
```

---

## 目录结构

```text
holo-card-25d/
├── holo_card.py                     # 统一 CLI 总入口（demo / upscale / render / mux / gif）
├── quickstart_windows.bat           # Windows 懒人双击脚本
├── web/index.html                   # 零安装单文件交互网页（鼠标 / 陀螺仪 / 一键录屏）
├── colab/mmaudio_sound_studio.ipynb # 通用 Colab 同步音效笔记本（MMAudio large_44k_v2）
├── scripts/
│   ├── make_demo_layers.py          # 原创免版权 5 层示例卡生成器
│   ├── upscale_layers.py            # 欧氏距离延展 + Real-ESRGAN 零黑边 4x 超分
│   ├── render_card.py               # 2x SSAA + Premultiplied Alpha + 全分辨镭射渲染器
│   └── mux_audio.py                 # 零损音画封装 + -14 LUFS 响度标准化 + GIF 导出
└── examples/demo_layers/            # 示例 5 层拆层图
```

## License

MIT License — 欢迎自由魔改、二创与分享。
