# 知识图谱信息图生成器

把**一个人物**、**一篇课文**或**一首诗**做成 10 页竖版知识图谱信息图（1242×1863，可直接发公众号 / 小红书）。

**环境无关**：可以只读文档手工做，也可以跑脚本自动出图。不绑定任何特定平台。

---

## 这是什么

一套「内容方法论 + 可执行脚本」，解决一个问题：

**学生背了诗、读了人物，但只是记住结论，说不出好在哪。**

产物是 10 张信息图，每页一个主题，信息密度按「信息单元」算（22-40 个/页），不是按字数堆。

---

## 三种使用方式（按环境能力选）

| 方式 | 需要什么 | 适合 |
|---|---|---|
| **① 纯文档模式** | **只要读得懂 markdown** | WorkBuddy / Codex / Claude Code / 任何 AI 工具，或人手工做 |
| **② 脚本模式** | Python 3（可选 Pillow） | 能跑命令行 |
| **③ 自动生图模式** | Python 3 + 一个 OpenAI 兼容的图片 API | 要端到端出图 |

**`scripts/gen_pages.py` 会自动探测用哪一种，探测不到就降级到「只出提示词」。**

---

## 快速开始

### 方式 ①：纯文档（不用 Python）

1. 读 `SKILL.md` —— 七步流程
2. 读 `references/template-single-poem.md`（诗）或 `template-character.md`（人物）或 `template-place.md`（地方）
3. 照 `references/layer-design.md` 的层设计公式搭你的主题
4. 按 `references/prompt-skeleton.md` 手写每页的 body
5. 把每页 body 拼上骨架，粘到任意生图工具

**10 页 spec 的格式见 `examples/`，照抄改字就行。**

### 方式 ②：脚本（有 Python）

```bash
# 只出提示词，不生图 —— 任何环境都能用
python scripts/gen_pages.py my-spec.json --dry-run

# 输出到 my-spec 的 out_dir/pNN-prompt.txt
# 然后自己粘贴到任意生图工具
```

### 方式 ③：自动生图（有 API）

```bash
# 1. 配置
cp config.example.json config.json
# 编辑 config.json，填 base_url / api_key / model

# 2. 校验
python scripts/validate_spec.py my-spec.json

# 3. 出提示词（先看看对不对）
python scripts/gen_pages.py my-spec.json --dry-run

# 4. 生图
python scripts/gen_pages.py my-spec.json

# 5. 单页重做
python scripts/gen_pages.py my-spec.json --only 04

# 6. 沉淀（把这次的经验写回 skill）
python scripts/record_theme.py my-spec.json --type 古诗 --name "苏轼《饮湖上初晴后雨》"
```

---

## 配置：只需要服务商 + 密钥

**一个 api_key 不够** —— 密钥本身不带服务商信息。`sk-xxx` 这串字符不会告诉你它属于哪家。

要三样：`api_key` + `base_url` + `model`。

**但 base_url 和 model 可以从 `provider` 预设自动补全。**

### 最简写法（两行）

```json
{
  "provider": "openai",
  "api_key": "sk-..."
}
```

**就这两行，能跑。**

### 服务商预设

| `provider` | 自动填充 base_url | 自动填充 model | 备注 |
|---|---|---|---|
| **`openai`** | `https://api.openai.com/v1` | `gpt-image-1` | 官方 |
| **`zhipu`** | `https://open.bigmodel.cn/api/paas/v4` | `cogview-4` | 智谱，OpenAI 兼容 |
| **`dashscope`** | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `wanx-v1` | 阿里百炼（通义） |
| **`siliconflow`** | `https://api.siliconflow.cn/v1` | **需自填** | 硅基流动 |
| **`custom`** | **需自填** | **需自填** | 其他任何兼容接口 |

**⚠ 模型名会随厂商更新变化，上表以官方文档为准。** 拿不准就用 `custom` 自己填。

### 完整写法（覆盖任意字段）

```json
{
  "provider": "custom",
  "base_url": "https://your-api.example.com/v1",
  "api_key": "sk-...",
  "model": "your-image-model",
  "endpoint": "/images/generations",
  "size": "1024x1536",
  "size_mode": "dimensions",
  "retries": 5
}
```

**优先级（从高到低）：**

1. `--config` 参数
2. `KMAP_CONFIG` 环境变量指向的文件
3. skill 根目录的 `config.json`
4. 环境变量覆盖：`KMAP_PROVIDER` / `KMAP_BASE_URL` / `KMAP_API_KEY` / `KMAP_MODEL` / `KMAP_SIZE`

### 字段表

| 字段 | 必填 | 说明 |
|---|---|---|
| `provider` | **推荐** | 服务商预设名，自动补 base_url / model |
| `api_key` | **是** | 密钥 |
| `base_url` | 有预设可省 | API 基址（不含路径） |
| `model` | 有预设可省 | 模型名 |
| `endpoint` | 否 | 路径或完整 URL。空 → `{base_url}/images/generations` |
| `size` | 否 | 默认 `1024x1536`（2:3 竖图） |
| `size_mode` | 否 | `dimensions` / `aspect_ratio` / `aspectRatio` / `none` |
| `quality` | 否 | `auto` / `low` / `medium` / `high`（仅 OpenAI 系） |
| `timeout` | 否 | 单次请求秒数，默认 240 |
| `retries` | 否 | 重试次数，默认 5 |

### 检查配置对不对

```bash
python scripts/igen_lite.py
```

输出示例：

```
[igen_lite] provider: openai
[igen_lite] base_url: https://api.openai.com/v1
[igen_lite] api_key : sk-tes…cdef
[igen_lite] model   : gpt-image-1
[igen_lite] endpoint: /images/generations
[igen_lite] size    : 1024x1536 (dimensions)
[igen_lite] 就绪    : 是
```

缺东西会直接列出来：

```
[igen_lite] 就绪    : 否，缺 base_url/api_key/model
```

### 响应格式兼容四种

| 形态 | 例子 |
|---|---|
| ① | `{"data": [{"b64_json": "..."}]}`（OpenAI） |
| ② | `{"data": [{"url": "..."}]}` |
| ③ | `{"results": [{"url": "..."}]}`（grsai 等） |
| ④ | `{"url": "..."}` |

### 两个限制

**① 只支持同步接口。** 响应里有 `status: pending/running` 会明确报错并提示改用 `dsh` 通道。
**grsai 这类异步接口必须走 `dsh` 通道。**

**② 不是所有模型都支持 2:3 竖图。** 如果接口不接受 `1024x1536`：
- 改 `size_mode` 为 `aspect_ratio`，`size` 写 `2:3`
- 或 `size_mode` 为 `none`，不传尺寸，靠提示词里的「2:3」约束

## 目录结构

```
knowledge-map-infographic/
├── SKILL.md                       主文档：七步流程 + 三套模板 + 多主题通用
├── README.md                      本文件
├── LICENSE
├── config.example.json            配置模板（复制成 config.json）
├── references/
│   ├── template-single-poem.md    单诗模板（主）：九层 + 意境六步 + 单字深挖
│   ├── template-character.md      人物素材型
│   ├── template-place.md          地点型
│   ├── layer-design.md            多主题通用：层设计公式 + 八类主题 + 案例库
│   ├── prompt-skeleton.md         五区骨架 + 通用增强三条 + 划重点
│   ├── diagram-copy-spec.md       图解版拆法
│   ├── copywriting-rules.md       大白话 + 降 AI 味
│   └── storyboard.md              10 页序列 + 网格选择
├── scripts/
│   ├── gen_pages.py               主脚本：双通道 + 自动降级
│   ├── igen_lite.py               自包含生图（只依赖 PIL，可选）
│   ├── validate_spec.py           校验 spec（纯 Python）
│   └── record_theme.py            沉淀（进化回路，纯 Python）
└── examples/
    ├── fan-zhongyan.json           人物型示例
    └── sushi-yinhu.json            单诗型示例
```

---

## spec 格式

```json
{
  "topic": "苏轼",
  "subject": "北宋文豪苏轼（1037—1101），字子瞻，号东坡居士",
  "series": "高中语文 · 《饮湖上初晴后雨》体验式自学",
  "style_id": "guofeng-editorial",
  "model": "gpt-image-1",
  "size": "1024x1536",
  "target_size": [1242, 1863],
  "out_dir": "C:/output/sushi",
  "pages": [
    {
      "no": "01",
      "layout": "nav",
      "title": "学习导航 / 走进这首诗",
      "student": "托腮看横幅，眼睛发亮",
      "body": "**页码必须是「01 / 10」。** 顶部：..."
    }
  ]
}
```

**版式名（`layout`）可用别名：**

| 别名 | 也接受 | 版式 |
|---|---|---|
| `nav` | IG-039 / IG-001 | 顶部大标题 + 横幅 + 上二下三 + 卷轴 |
| `timeline` | IG-009 | 竖轴 + 圆形节点 |
| `annotated` | IG-002 | 卷轴 + 引线批注框 |
| `two-col` | IG-004 | 左右两栏对照 |
| `contrast` | IG-011 | 前后/快慢对照 |
| `gallery` | IG-005 | 大主视觉 + 图鉴格 |
| `lecture` | IG-033 / IG-031 | 讲义式高密模块卡 |
| `ladder` | IG-010 | 阶梯进阶 |
| `path-map` | IG-020 | 虚线路径地图 |
| `summary` | IG-038 / IG-030 / IG-047 | 单栏多块堆叠 |

**风格名（`style_id`）：**

| 别名 | 也接受 | 风格 |
|---|---|---|
| `guofeng-editorial` | FE-012 | 中国工笔淡彩编辑插画（默认） |
| `guofeng-ink` | FE-013 | 中国水墨写意 |
| `handdrawn-note` | FE-022 | 手绘学习笔记 |

---

## 兼容性说明

| 工具 | 怎么用 |
|---|---|
| **DeepSeek Harness (DSH)** | 放进 `~/.dsh/skills/`，会自动出现在 skill 目录。有墨鱼工作台时自动走 `dsh` 通道 |
| **WorkBuddy** | 见下方「WorkBuddy 安装」 |
| **Codex / Claude Code** | 在项目里放本目录，`AGENTS.md` 或对话里指向 `SKILL.md`。用方式 ① 或 ② |
| **任何 AI 工具** | 把 `SKILL.md` 和 `references/*.md` 内容喂进去，照流程走 |
| **人手工** | 直接照 `references/` 读，用 `examples/` 的 spec 当模板 |

**没有生图能力也能用**：`--dry-run` 输出纯文本提示词，粘贴到 Midjourney / 即梦 / 豆包 / Seedream 等任何工具都行。

---

## WorkBuddy 安装

**两步：**

**① 拷目录**

把整个 `knowledge-map-infographic/` 放进 WorkBuddy 的 skills 目录。

**② 决定用哪种方式**

| 情况 | 做法 |
|---|---|
| **WorkBuddy 环境有 Python** | 建 `config.json`（两行：`provider` + `api_key`），能自动生图 |
| **没有 Python** | **不用配置**，纯文档模式：照 `SKILL.md` 走流程，手写 spec，提示词粘到 WorkBuddy 的生图功能里 |

**不确认有没有 Python 就这样试：**

```
在 WorkBuddy 里让 AI 执行：python scripts/igen_lite.py
```

**能看到配置输出 = 有 Python；报「找不到 python」= 用纯文档模式。**

**③ 有 Python 时的最简配置**

```bash
cd knowledge-map-infographic
# 建 config.json，只写两行
{"provider": "openai", "api_key": "sk-..."}
```

换服务商就改 `provider`（`openai` / `zhipu` / `dashscope` / `siliconflow` / `custom`）。

## 依赖

| 依赖 | 必需 | 说明 |
|---|---|---|
| **Python 3.8+** | 方式 ②③ | 只用标准库 |
| **Pillow** | 可选 | 缩放图片到目标尺寸；没有就输出原始尺寸 |
| **图片 API** | 方式 ③ | 任何 OpenAI 兼容接口 |

**不需要**：墨鱼创作工作台、handraw-style 图库、任何特定平台。

---

## 两条通道的区别

| | `dsh` 通道 | `lite` 通道 |
|---|---|---|
| **触发条件** | 检测到 `image-gen.py` 且工作台已配置 | 检测到 `config.json` 或环境变量 |
| **提示词增强** | 图型 474 字 + 风格 266 字（来自 handraw 库） | 自带版式简述（约 60 字）+ 风格简述（约 130 字） |
| **参考图** | 支持（handraw 风格参考图） | 不支持 |
| **版式精度** | 略高 | 略低（body 描述已经很详细，实测差别不大） |
| **依赖** | 工作台 + 65 MB 图库 + 密钥库 | **130 KB + 一个 config.json** |

**强制走某条通道：** `--backend dsh` / `--backend lite` / `--backend dry`

---

## 许可证

MIT。见 `LICENSE`。

---

## 已知限制

| 限制 | 说明 |
|---|---|
| **人像一致性** | `lite` 通道无法保持跨页人像一致（没有参考图机制）。要一致就走 `dsh` 通道，或在生图工具里用垫图 |
| **单字错字** | 生僻字（黜/谪/斡）和形近字（幕/慕）模型会画错。**文案层就要避开**，见 `references/diagram-copy-spec.md` |
| **长行会崩** | 每行超过 28 字，模型容易漏字变形。校验器会警告 |
| **生图不稳定** | 服务端过载时自动重试 5 次，仍可能失败。提示词已落盘，可直接重跑 |

---

## 贡献

**这个 skill 的进化方式是「沉淀」：**

做完一个新主题后跑一次

```bash
python scripts/record_theme.py my-spec.json --type 现代文 --name "朱自清《背影》"
```

它会把这个主题的层结构写进 `references/layer-design.md` 的案例库。
**下次做同类主题就有现成方案可抄。**

新增主题类型的层方案时，也请一起更新 `references/layer-design.md` 第二节。
