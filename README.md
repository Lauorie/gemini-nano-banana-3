# gemini-nano-banana-3：图片转可编辑 SVG

用 Google **Nano Banana 3**（`gemini-nano-banana-3`）的官方 `svg_layering` 任务，把一张已有图片转成可编辑的分层 SVG。
调用方式来自官方 cookbook：[Get_Started_Nano_Banana.ipynb](https://github.com/google-gemini/cookbook/blob/main/quickstarts/Get_Started_Nano_Banana.ipynb)。

## 必须知道的三件事

1. **只能直连 Google 的 Interactions API**（`v1beta/interactions`）。OpenRouter 等 OpenAI 兼容网关的 `chat/completions` 传不了 `svg_layering` 这个任务参数，实测只会返回一张重画的 JPEG，拿不到 SVG。
2. **key 必须是付费层**。免费层对这个模型的额度是 0，会返回 `429 ... limit: 0 ... on Free Tier`。
3. **不要用"让模型把 SVG 当文本写出来"的方式**（普通 chat 接口 + 提示词）。那样单张要 5–25 分钟、经常超时被截断、插画会画成色块。

## 快速开始

```bash
pip install -r requirements.txt
export GEMINI_API_KEY=...        # 付费层的 Google AI Studio key

# 转换：输出到 out/svg/*.svg 和 out/preview/*.png
python image_to_svg.py out path/to/a.png path/to/b.png --workers 4

# 可选：渲染 SVG 并和原图上下拼接，用于人工检查
python render_compare.py path/to out
```

已存在 `out/svg/<name>.svg` 的图片会被跳过，可以直接重跑来补失败的。每张的耗时、用量、错误写在 `out/records.jsonl`。

## 请求格式

`POST https://generativelanguage.googleapis.com/v1beta/interactions`，请求头 `x-goog-api-key: <key>`。

```json
{
  "model": "gemini-nano-banana-3",
  "input": [
    {"type": "image", "mime_type": "image/png", "data": "<图片 base64>"},
    {"type": "text", "text": "Convert this image into a faithful, editable layered SVG."}
  ],
  "response_modalities": ["text", "image"],
  "generation_config": {
    "image_config": {"task": "svg_layering"},
    "thinking_level": "medium"
  },
  "response_format": {"type": "image", "aspect_ratio": "16:9", "image_size": "2K"}
}
```

| 字段 | 说明 |
|---|---|
| `generation_config.image_config.task` | 固定为 `svg_layering`，这是触发 SVG 输出的开关 |
| `response_format.aspect_ratio` | 只能取 14 个固定值之一：`1:1 2:3 3:2 3:4 4:3 4:5 5:4 9:16 16:9 21:9 1:4 4:1 1:8 8:1`。脚本自动选最接近原图的一个 |
| `response_format.image_size` | `1K` / `2K` / `4K` / `8K`，必须大写 K。本仓库测试用的是 `2K` |
| `thinking_level` | 测试用的是官方示例里的 `medium` |
| 客户端超时 | 官方建议 ≥ 300 秒；脚本默认 600 秒 |

官方限制：`svg_layering` 只支持单轮（不能带 `previous_interaction_id`），不能带 `tools`。

## 响应格式

结果在 `steps[].content[]` 里，是两个 `type: "image"` 的块，`data` 为 base64：

- `mime_type: image/svg+xml`：分层 SVG（要的就是这个）
- `mime_type: image/png`：模型同时给的位图预览

`usage` 里有 `total_input_tokens`、`total_output_tokens`、`total_thought_tokens`，可用于计费统计。

## 在代码里调用

```python
from image_to_svg import SvgConfig, image_to_svg

result = image_to_svg(image_bytes, "image/png", width, height, SvgConfig(), api_key=key)
if result.svg:
    save(result.svg)          # bytes
else:
    log(result.error)         # 不会因为 API 报错而抛异常
```

脚本已内置重试（默认 3 次）：429、5xx、网络错误，以及 `prohibited_content`。

## 实测数据（24 张论文配图）

| 项目 | 结果 |
|---|---|
| 成功率 | 24/24（其中 1 张首次被内容审核拦截 `prohibited_content`，原样重试通过） |
| 单张耗时 | 41–224 秒 |
| 单张用量 | 输入约 1.1K token；输出 3K–51K token；思考 5K–11K token |
| SVG 构成 | 8 张纯矢量；16 张内嵌 1–27 张 PNG（照片、复杂插画） |
| SVG 体积 | 纯矢量几十 KB；带位图的通常几 MB，最大 45 MB |

费用没有对过 Google 账单。按 OpenRouter 对该模型的标价（输入 $1.5、文本输出 $7.5、图片输出 $30 / 百万 token）粗估，平均每张约 $0.2。

## 上线前要处理的问题

- **输出是矢量和位图的混合**：文字是 `<text>`，框线箭头是矢量，照片和复杂插画是内嵌的 base64 PNG，且常常多个对象合在一张位图里，不能逐个编辑。
- **内嵌位图是模型重画的**，不是从原图裁出来的像素，细节可能和原图有差异。
- **文件可能很大**：建议入库前把内嵌 PNG 压缩或拆成外链。
- **宽高比会被归档**：原图比例不在 14 个档位里时，画布比例会变，内容位置随之偏移。
- **字体依赖 Google Fonts**：SVG 用 `@import` 加载 Inter、Noto Sans SC 等网络字体，国内或离线环境会回退到其他字体。
- **`text-rendering: geometricPrecision`**：模型会给文字加这个属性，cairosvg 遇到它会把字渲染成乱码。如果后端用 cairosvg 出缩略图，需要先去掉（见 `render_compare.py`）。
- **耗时 1–4 分钟**：不适合同步接口，建议做成异步任务。
- **内容审核**：正常的论文配图也可能偶发被拦，需要重试。

## 文件

| 文件 | 作用 |
|---|---|
| `image_to_svg.py` | 调用接口、重试、保存 SVG 和预览；可当命令行用，也可 import |
| `render_compare.py` | 用 cairosvg 渲染 SVG，并和原图拼成对比图 |
| `.env.example` | 需要的环境变量 |
