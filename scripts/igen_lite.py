#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""igen_lite —— 自包含生图模块（零外部依赖，除 PIL）

不依赖墨鱼创作工作台、不依赖 handraw-style 图库。
只需要：Python 3 + Pillow + 一个 OpenAI 兼容的图片 API。

配置来源（优先级从高到低）：
  1. --config 参数指定的文件
  2. 环境变量 KMAP_CONFIG 指向的文件
  3. skill 根目录的 config.json
  4. 环境变量：KMAP_BASE_URL / KMAP_API_KEY / KMAP_MODEL / KMAP_SIZE

支持两种尺寸写法：
  size_mode = "dimensions"   → 传 "1024x1536"
  size_mode = "aspect_ratio" → 传 "2:3"

API 兼容：
  POST {base_url}/images/generations
  body: {"model", "prompt", "size"|"aspect_ratio", "n", "response_format": "b64_json"}
  返回：{"data": [{"b64_json": "..."}]} 或 {"data": [{"url": "..."}]}
"""
import base64
import io
import json
import os
import random
import time
import urllib.error
import urllib.request

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ══════════════════════════════════════════════════════════════════════
# 服务商预设 —— 只填 provider + api_key 就能跑
# 模型名会过时，以各家官方文档为准；不确定就选 custom 自己填
# ══════════════════════════════════════════════════════════════════════
PROVIDER_PRESETS = {
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-image-1",
        "size": "1024x1536",
        "size_mode": "dimensions",
    },
    "zhipu": {
        # 智谱 BigModel，OpenAI 兼容
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "cogview-4",
        "size": "1024x1536",
        "size_mode": "dimensions",
    },
    "dashscope": {
        # 阿里云百炼（通义），compatible-mode
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "wanx-v1",
        "size": "1024x1536",
        "size_mode": "dimensions",
    },
    "siliconflow": {
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "",          # 必填，见官方文档
        "size": "1024x1536",
        "size_mode": "dimensions",
    },
    "custom": {
        "base_url": "",
        "model": "",
        "size": "1024x1536",
        "size_mode": "dimensions",
    },
}

# ══════════════════════════════════════════════════════════════════════
# 风格简述 —— 原创文字，替代 handraw-style 的 FE-012 描述
# 只保留出图真正需要的视觉约束
# ══════════════════════════════════════════════════════════════════════
STYLE_BRIEFS = {
    "guofeng-editorial": (
        "画风：中国工笔淡彩编辑插画。线条细致有书写性，颜色雅致（墨蓝、赭石、淡青），"
        "不施重彩。米黄宣纸底，边缘淡墨远山、松枝或银杏点缀，右上角一枚朱红方形印章。"
        "整体像一本精致的中文教辅内页，有书卷气但不古板。"
    ),
    "guofeng-ink": (
        "画风：中国水墨写意。墨色层次清透，大量留白，笔触有飞白与枯笔。"
        "米白宣纸底，只用墨与极淡的花青赭石点染。整体清冷、克制、有余韵。"
    ),
    "handdrawn-note": (
        "画风：手绘笔记风。细钢笔线条，浅淡马克笔上色，边角有轻微纸张纹理。"
        "颜色明快但不刺眼。整体像一页认真做过的学习手账。"
    ),
}

# ══════════════════════════════════════════════════════════════════════
# 版式简述 —— 原创文字，替代 handraw-style 的 IG-xxx 描述
# 只描述「结构」，不描述内容
# ══════════════════════════════════════════════════════════════════════
LAYOUT_BRIEFS = {
    "nav": "版式：顶部大标题区（系列名 + 编号徽章 + 主标题 + 右上页码 + 导语条），中部通栏横幅主视觉，下半区不规则分成上二下三两段，底部一条卷轴总结。",
    "timeline": "版式：一条竖向曲线或直轴从上到下，轴上均匀分布圆形节点，每个节点左侧小插画、右侧三到五行文字。轴旁可留一条窄栏放补充说明。",
    "annotated": "版式：上方一条横置卷轴承载主要文本，卷轴四周伸出细引线，连到若干带标题的小方框，方框内是批注。底部一条横条收束。",
    "two-col": "版式：左右两栏等宽对照，两栏结构对称但内容不同，中间可有一条细分隔线。适合「A 与 B」的对比。",
    "contrast": "版式：左右两组并列，一组讲前面、一组讲后面，或一组讲慢、一组讲快。两组的视觉重量相当。",
    "gallery": "版式：上方一张大主视觉（占高约三成），下方二行二列或二行三列的小卡片，每卡一张小插画加两到四行说明。",
    "lecture": "版式：讲义式高密排版。多个带深色标题条的模块卡，模块之间有细线分隔，每卡内三到六条项目符号。整体紧凑但边界清楚。",
    "ladder": "版式：阶梯式。五到六个等距的台阶或圆节点，用箭头从左到右或从下到上串联，每级配一行说明。",
    "path-map": "版式：路径地图。一个起点节点用虚线分出三到五条路线，每条路线末端一个目的地卡片，路线旁配极小的插画。背景可有淡墨山川纹理。",
    "summary": "版式：单栏多块堆叠。从上到下五到六个横块，每块一条深色标题条加内容，块与块之间用细线或留白分隔。适合总结与检测页。",
    "layered": "版式：分层结构。上方一层横向分区，每区一条深色层名标签加内容；下方可再分两层，层与层之间用向下箭头表示递进。",
    "tree": "版式：树状或放射状。中心一个主节点，向四周分出四到六条分支，每条分支末端一个标签卡片，分支用细线连接。",
    "matrix": "版式：矩阵或多象限。一个十字坐标分成四格，或二行二列四格，每格一个独立模块，格子之间用细线分隔。",
    "bignum": "版式：大数字冲击。横向排三到四个超大数字，每个数字下方两行说明，数字用朱红，说明用常规字。",
}

# 匹配别名（用户写 IG-039 也能用）
LAYOUT_ALIAS = {
    "IG-039": "nav", "IG-001": "nav", "IG-006": "nav",
    "IG-009": "timeline", "IG-049": "timeline",
    "IG-002": "annotated", "IG-026": "annotated",
    "IG-004": "two-col", "IG-003": "two-col", "IG-011": "contrast",
    "IG-005": "gallery", "IG-029": "gallery",
    "IG-033": "lecture", "IG-031": "lecture", "IG-032": "lecture",
    "IG-010": "ladder", "IG-013": "ladder",
    "IG-020": "path-map", "IG-018": "path-map",
    "IG-038": "summary", "IG-030": "summary", "IG-047": "summary", "IG-048": "summary",
    "IG-012": "layered", "IG-027": "layered",
    "IG-017": "tree", "IG-016": "tree",
    "IG-014": "matrix", "IG-024": "matrix",
    "IG-022": "bignum",
}

STYLE_ALIAS = {
    "FE-012": "guofeng-editorial",
    "guofeng-editorial": "guofeng-editorial",
    "FE-013": "guofeng-ink",
    "FE-022": "handdrawn-note",
}

# 通用外观前缀（与完整通道保持一致）
BASE_TPL = (
    '**本页主角：{subject}。画面出现的所有人物姓名只能是{topic}。**'
    '一张竖版中文知识图谱信息图，2:3。'
    '**配色：米黄底 + 墨蓝标题 + 朱红强调 + 墨绿辅助。**'
    '{style}'
    '{layout}'
    '**四周留 8% 安全边距，标题不贴顶边，底部横条完整在画面内。**'
    '**每一行文字不超过 22 个字，全部用短句，不要出现长段落。**'
    '所有中文笔画完整、字形正确、能逐字读出。'
    '主题：{body}'
)

STUDENT_TPL = (
    '**学生角色**：15-17 岁中国高中生，扎马尾，蓝白校服，工笔淡彩，'
    '颜色比主角淡一档，占画面高度约六分之一，'
    '姿态{POS}，表情愉悦专注，视线朝向本页重点。'
)

PRIORITY = (
    '**优先级：以上内容如有冲突，以「主题」的描述为准。**'
    '**本页的页码、模块名、分栏方式一律以「主题」为准。**'
)


# ══════════════════════════════════════════════════════════════════════
# 配置
# ══════════════════════════════════════════════════════════════════════
def load_config(path=None):
    """分层加载配置。返回 dict（含 base_url / api_key / model / size 等）。"""
    candidates = []
    if path:
        candidates.append(path)
    if os.environ.get("KMAP_CONFIG"):
        candidates.append(os.environ["KMAP_CONFIG"])
    candidates.append(os.path.join(SKILL_ROOT, "config.json"))

    raw = {}
    for p in candidates:
        if p and os.path.isfile(p):
            try:
                with io.open(p, encoding="utf-8-sig") as f:
                    raw.update(json.load(f))
            except Exception as e:
                raise SystemExit("配置文件解析失败 %s: %s" % (p, e))
            break

    # 先套服务商预设，再用配置里写死的字段覆盖
    prov = (raw.get("provider") or os.environ.get("KMAP_PROVIDER") or "").strip().lower()
    cfg = dict(PROVIDER_PRESETS.get(prov, {}))
    cfg["provider"] = prov
    for k, v in raw.items():
        if v not in (None, ""):
            cfg[k] = v

    # 环境变量覆盖
    for env, key in (
        ("KMAP_BASE_URL", "base_url"), ("OPENAI_BASE_URL", "base_url"),
        ("KMAP_API_KEY", "api_key"), ("OPENAI_API_KEY", "api_key"),
        ("KMAP_MODEL", "model"),
        ("KMAP_SIZE", "size"),
        ("KMAP_SIZE_MODE", "size_mode"),
        ("KMAP_QUALITY", "quality"),
    ):
        v = os.environ.get(env)
        if v:
            cfg[key] = v

    cfg.setdefault("size", "1024x1536")
    cfg.setdefault("size_mode", "dimensions")
    cfg.setdefault("timeout", 240)
    cfg.setdefault("retries", 5)
    return cfg


def missing_fields(cfg):
    """返回还缺哪些必填项。"""
    need = [("base_url", "服务商地址"), ("api_key", "密钥"), ("model", "模型名")]
    return [(k, d) for k, d in need if not cfg.get(k)]


def config_ready(cfg):
    return not missing_fields(cfg)


def mask_key(k):
    if not k:
        return "（未设置）"
    return k[:6] + "…" + k[-4:] if len(k) > 12 else "***"


# ══════════════════════════════════════════════════════════════════════
# 提示词拼装
# ══════════════════════════════════════════════════════════════════════
def resolve_style(spec):
    sid = spec.get("style_id") or "guofeng-editorial"
    key = STYLE_ALIAS.get(sid, sid)
    return STYLE_BRIEFS.get(key, STYLE_BRIEFS["guofeng-editorial"])


def resolve_layout(page):
    lid = page.get("layout") or "nav"
    key = LAYOUT_ALIAS.get(lid, lid)
    return LAYOUT_BRIEFS.get(key) or LAYOUT_BRIEFS["lecture"]


def build_prompt(spec, page):
    """拼一页的提示词（lite 通道）。"""
    topic = spec.get("topic") or ""
    subject = spec.get("subject") or topic
    body = page.get("body", "")
    if page.get("student"):
        body += STUDENT_TPL.replace("{POS}", page["student"])

    head = BASE_TPL.format(
        subject=subject, topic=topic,
        style=resolve_style(spec), layout=resolve_layout(page), body=body,
    )
    return head + PRIORITY


# ══════════════════════════════════════════════════════════════════════
# 生图
# ══════════════════════════════════════════════════════════════════════
def _post(url, payload, api_key, timeout):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + api_key)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _extract_image(resp, timeout):
    """从响应里取图片字节。兼容四种常见形态：

      ① {"data": [{"b64_json": "..."}]}        OpenAI
      ② {"data": [{"url": "..."}]}             OpenAI 变体
      ③ {"results": [{"url": "..."}]}          grsai 等
      ④ {"url": "..."}                          极简
    """
    # 异步任务未完成
    status = str(resp.get("status", "")).lower()
    if status and status not in ("succeeded", "success", "completed", "finished"):
        raise RuntimeError(
            "接口返回异步状态 %r —— lite 通道不支持轮询。"
            "grsai 这类异步接口请改用 dsh 通道（--backend dsh）。" % status
        )

    items = resp.get("data") or resp.get("results") or []
    it = items[0] if items else resp

    if isinstance(it, dict):
        if it.get("b64_json"):
            return base64.b64decode(it["b64_json"])
        if it.get("url"):
            with urllib.request.urlopen(it["url"], timeout=timeout) as r:
                return r.read()

    raise RuntimeError("响应里找不到图片：%s" % str(resp)[:220])


def generate(prompt, cfg):
    """调一次生图接口。返回 (bytes, 耗时秒)。失败抛 RuntimeError。"""
    miss = missing_fields(cfg)
    if miss:
        lines = ["生图配置不全，还缺："]
        for k, d in miss:
            lines.append("  ✗ %-9s（%s）" % (k, d))
        lines.append("")
        lines.append("最省事的做法：config.json 里只写两行")
        lines.append('  {"provider": "openai", "api_key": "sk-..."}')
        lines.append("可选 provider：%s" % " / ".join(PROVIDER_PRESETS))
        lines.append("不确定服务商就写 provider: \"custom\"，再自填 base_url 和 model。")
        raise RuntimeError("\n".join(lines))

    # endpoint 可以是完整 URL，也可以是相对路径
    ep = (cfg.get("endpoint") or "").strip()
    base = (cfg.get("base_url") or "").rstrip("/")
    if ep.startswith("http"):
        url = ep
    elif ep:
        url = base + "/" + ep.lstrip("/")
    else:
        url = base + "/images/generations" if "/images" not in base else base

    retries = int(cfg.get("retries") or 5)
    last = None
    for attempt in range(1, retries + 1):
        payload = {
            "model": cfg["model"],
            "prompt": prompt,
            "n": 1,
            "response_format": "b64_json",
        }
        if cfg.get("size_mode") == "aspect_ratio":
            payload["aspect_ratio"] = cfg.get("size") or "2:3"
        elif cfg.get("size_mode") == "aspectRatio":
            payload["aspectRatio"] = cfg.get("size") or "2:3"
        elif cfg.get("size_mode") == "none":
            pass
        else:
            payload["size"] = cfg.get("size") or "1024x1536"
        if cfg.get("quality"):
            payload["quality"] = cfg["quality"]
        if cfg.get("response_format_off"):
            payload.pop("response_format", None)

        t0 = time.time()
        try:
            resp = _post(url, payload, cfg["api_key"], int(cfg.get("timeout") or 240))
            blob = _extract_image(resp, int(cfg.get("timeout") or 240))
            return blob, time.time() - t0
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:200]
            except Exception:
                pass
            last = "HTTP %d %s" % (e.code, body)
            if e.code in (400, 401, 403, 404):
                raise RuntimeError(last)  # 配置类错误，重试没用
        except Exception as e:
            last = "%s: %s" % (type(e).__name__, str(e)[:160])

        if attempt < retries:
            wait = min(90, 8 * attempt + random.uniform(0, 4))
            print("    第 %d 次失败（%s），等 %.0fs" % (attempt, last[:70], wait))
            time.sleep(wait)

    raise RuntimeError("重试 %d 次仍失败：%s" % (retries, last))


def resize_to(blob, target_w, target_h):
    """按目标尺寸缩放（LANCZOS），返回 PNG 字节。"""
    try:
        from PIL import Image
    except ImportError:
        return blob  # 没有 PIL 就原样返回
    im = Image.open(io.BytesIO(blob)).convert("RGB")
    if (im.width, im.height) != (target_w, target_h):
        im = im.resize((int(target_w), int(target_h)), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def self_check(cfg):
    """打印配置摘要，用于排查。"""
    print("  [igen_lite] provider: %s" % (cfg.get("provider") or "（未指定）"))
    print("  [igen_lite] base_url: %s" % (cfg.get("base_url") or "（未设置）"))
    print("  [igen_lite] api_key : %s" % mask_key(cfg.get("api_key")))
    print("  [igen_lite] model   : %s" % (cfg.get("model") or "（未设置）"))
    print("  [igen_lite] endpoint: %s" % (cfg.get("endpoint") or "/images/generations"))
    print("  [igen_lite] size    : %s (%s)" % (cfg.get("size"), cfg.get("size_mode")))
    miss = missing_fields(cfg)
    print("  [igen_lite] 就绪    : %s" % ("是" if not miss else "否，缺 " + "/".join(k for k, _ in miss)))


if __name__ == "__main__":
    self_check(load_config())
    print("\n  可用风格：")
    for k in STYLE_BRIEFS:
        print("    " + k)
    print("\n  可用版式：")
    for k in LAYOUT_BRIEFS:
        print("    " + k)
