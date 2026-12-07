#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_pages.py —— 10 页知识图谱批量生图（双通道，环境无关）

四条通道，自动降级：

  dsh    → 用墨鱼创作工作台的 image-gen.py（有完整风格/图型增强）
  lite   → 用本 skill 自带的 igen_lite.py（只要一个 OpenAI 兼容 API）
  dry    → 只输出提示词，不生图（任何环境都能用，包括没有 Python 生图能力时）
  plain  → 不跑脚本，直接照 SKILL.md 手写 spec

用法：
    python gen_pages.py spec.json                    # 自动选通道
    python gen_pages.py spec.json --dry-run          # 只出提示词
    python gen_pages.py spec.json --backend lite     # 强制用自带通道
    python gen_pages.py spec.json --backend dsh      # 强制用工作台通道
    python gen_pages.py spec.json --only 04          # 只做第 4 页
    python gen_pages.py spec.json --config my.json   # 指定配置

提示词永远会写到 pNN-prompt.txt，无论用哪条通道、即使生图失败。
"""
import argparse
import importlib.util
import io
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

PRIORITY = (
    '**优先级：以上内容如有冲突，「主题」里的描述优先于「排版要求」。'
    '排版要求只参考五区骨架（顶部标题区/通栏横幅/内容区/底部卷轴/学生角色），'
    '不要照搬其中的页码写法、模块名称或分栏方式。'
    '本页的页码、模块名、分栏方式一律以「主题」为准。**'
)

BASE_TPL = (
    '**本页主角：{subject}。'
    '画面出现的所有人物姓名只能是{topic}。**'
    '一张竖版中文知识图谱信息图，2:3。'
    '画风：中国工笔淡彩，米黄宣纸底，边缘淡墨远山与松枝，右上角朱红方形印章。'
    '配色：米黄底 + 墨蓝标题 + 朱红强调 + 墨绿辅助。'
    '**四周留 8% 安全边距，标题不贴顶边，底部横条完整在画面内。**'
    '**每一行文字不超过 22 个字，全部用短句，不要出现长段落。**'
    '所有中文笔画完整、字形正确、能逐字读出。'
)

STUDENT_TPL = (
    '**学生角色**：15-17 岁中国高中生，扎马尾，蓝白校服，工笔淡彩，'
    '颜色比主角淡一档，占画面高度约六分之一，'
    '姿态{POS}，表情愉悦专注，视线朝向本页重点。'
)


# ══════════════════════════════════════════════════════════════════════
# 通道探测
# ══════════════════════════════════════════════════════════════════════
def find_igen(spec):
    """找工作台的 image-gen.py。找不到返回 None。"""
    cands = [
        spec.get("igen"),
        os.environ.get("IGEN_PATH"),
        r"C:\data\test\dsh-workbench\tools\image-gen.py",
        os.path.join(SKILL_ROOT, "..", "..", "dsh-workbench", "tools", "image-gen.py"),
    ]
    for p in cands:
        if p and os.path.isfile(p):
            return os.path.abspath(p)
    return None


def load_igen(path):
    sys.path.insert(0, os.path.dirname(path))
    sp = importlib.util.spec_from_file_location("igen", path)
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    return mod


def detect_backend(spec, force=None):
    """返回 (backend, 说明)。"""
    if force and force != "auto":
        return force, "手动指定"

    if spec.get("backend") and spec["backend"] != "auto":
        return spec["backend"], "spec 指定"

    envb = os.environ.get("KMAP_BACKEND")
    if envb:
        return envb, "环境变量指定"

    # 优先 dsh（版式增强更全）
    ipath = find_igen(spec)
    if ipath:
        try:
            m = load_igen(ipath)
            cfg = m.load_model_cfg(spec.get("workdir") or os.getcwd())
            if cfg.get("submitUrl") or cfg.get("openaiUrl"):
                return "dsh", "检测到工作台 image-gen.py"
        except Exception:
            pass

    # 退到 lite
    try:
        import igen_lite
        cfg = igen_lite.load_config()
        if igen_lite.config_ready(cfg):
            return "lite", "检测到 config.json / 环境变量里的 API"
    except Exception:
        pass

    return "dry", "没有可用生图通道，只出提示词"


# ══════════════════════════════════════════════════════════════════════
# dsh 通道
# ══════════════════════════════════════════════════════════════════════
def reorder_prompt(send_zh):
    """把「主题」从第 2 段移到最后，并加优先级声明。

    原顺序：图型 → 主题 → 排版要求 → 风格 → 参考图约束
    新顺序：图型 → 排版要求 → 风格 → 主题 → 优先级 → 参考图约束
    """
    i_t = send_zh.find("主题：")
    i_l = send_zh.find("排版要求：")
    i_s = send_zh.find("风格名称：")
    i_r = send_zh.find("【参考图使用约束】")
    if min(i_t, i_l, i_s) < 0:
        return send_zh
    head = send_zh[:i_t]
    theme = send_zh[i_t:i_l]
    layout = send_zh[i_l:i_s]
    style = send_zh[i_s:i_r] if i_r > 0 else send_zh[i_s:]
    ref = send_zh[i_r:] if i_r > 0 else ""
    return head + layout + style + theme + PRIORITY + ref


def prompt_dsh(m, spec, page):
    topic = spec.get("topic") or ""
    subject = spec.get("subject") or topic
    body = page.get("body", "")
    if page.get("student"):
        body += STUDENT_TPL.replace("{POS}", page["student"])
    theme = BASE_TPL.format(topic=topic, subject=subject) + body
    d = m.build_prompt(
        spec.get("style_id", "FE-012"), theme, None,
        page.get("layout", "IG-040"), True, model=spec.get("model", "gpt-image-2.6"),
    )
    return reorder_prompt(d["sendZh"]), (d.get("refPath") or None)


def gen_dsh(m, spec, page, prompt, ref):
    cfg = m.load_model_cfg(spec.get("workdir") or os.getcwd())
    cfg["model"] = spec.get("model", "gpt-image-2.6")
    images = [m.ref_to_b64(ref)] if ref else []
    size = spec.get("size", "1024x1536")
    for attempt in range(1, 6):
        try:
            blob, secs, _ = m.generate_once(cfg, prompt, images, size, "")
            return blob, secs
        except RuntimeError as e:
            msg = str(e)[:110]
            load = any(k in msg.lower() for k in ("excessive", "load", "429", "timeout", "超时"))
            if "violation" in msg or attempt == 5:
                return None, 0
            wait = 60 + attempt * 15 if load else 25
            print("    第 %d 次失败(%s)，等 %ds" % (attempt, "load" if load else "other", wait))
            time.sleep(wait)
    return None, 0


# ══════════════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════════════
def main():
    ap = argparse.ArgumentParser(description="10 页知识图谱批量生图（双通道）")
    ap.add_argument("spec", help="spec JSON 路径")
    ap.add_argument("--only", help="只生成指定页，如 04")
    ap.add_argument("--dry-run", action="store_true", help="只输出提示词，不生图")
    ap.add_argument("--backend", choices=["auto", "dsh", "lite", "dry"], default="auto")
    ap.add_argument("--config", help="lite 通道的配置文件路径")
    ap.add_argument("--sleep", type=float, default=2.0, help="页间隔秒数")
    args = ap.parse_args()

    with io.open(args.spec, encoding="utf-8-sig") as f:
        spec = json.load(f)

    pages = spec.get("pages") or []
    if not pages:
        sys.exit("spec 里没有 pages")

    out_dir = spec.get("out_dir") or "."
    os.makedirs(out_dir, exist_ok=True)
    tw, th = spec.get("target_size", [1242, 1863])

    backend, why = detect_backend(spec, args.backend)
    if args.dry_run:
        backend = "dry"
        why = "--dry-run"

    print("  通道: %s（%s）" % (backend, why))
    print("  输出: %s" % out_dir)

    # 通道初始化
    m = None
    if backend == "dsh":
        ipath = find_igen(spec)
        print("  image-gen: %s" % ipath)
        m = load_igen(ipath)
    elif backend == "lite":
        import igen_lite
        lcfg = igen_lite.load_config(args.config)
        igen_lite.self_check(lcfg)
        if not igen_lite.config_ready(lcfg) and not args.dry_run:
            sys.exit("lite 通道配置不全，见 config.example.json")

    print("  共 %d 页%s\n" % (len(pages), "  [DRY]" if backend == "dry" else ""))

    ok, fail = [], []
    for page in pages:
        code = str(page["no"]).zfill(2)
        if args.only and code != args.only.zfill(2):
            continue

        # ── 拼提示词（两条通道各走各的） ──
        ref = None
        if backend == "dsh":
            prompt, ref = prompt_dsh(m, spec, page)
        else:
            import igen_lite
            prompt = igen_lite.build_prompt(spec, page)

        pfile = os.path.join(out_dir, "p%s-prompt.txt" % code)
        with io.open(pfile, "w", encoding="utf-8", newline="\n") as f:
            f.write(prompt)

        n_han = len([c for c in prompt if "\u4e00" <= c <= "\u9fff"])
        print("[%s] %-32s 提示词 %d 字(%d 汉字)" % (
            code, page.get("title", "")[:30], len(prompt), n_han))

        if backend == "dry":
            ok.append(code)
            continue

        # ── 生图 ──
        if backend == "dsh":
            blob, secs = gen_dsh(m, spec, page, prompt, ref)
        else:
            import igen_lite
            try:
                blob, secs = igen_lite.generate(prompt, lcfg)
            except RuntimeError as e:
                print("    ✗ %s" % str(e)[:200])
                blob, secs = None, 0

        if not blob:
            fail.append(code)
            continue

        if backend == "lite":
            import igen_lite
            blob = igen_lite.resize_to(blob, tw, th)
            buf = blob
        else:
            from PIL import Image
            im = Image.open(io.BytesIO(blob)).convert("RGB")
            b = io.BytesIO()
            im.resize((tw, th), Image.LANCZOS).save(b, "PNG")
            buf = b.getvalue()

        out = os.path.join(out_dir, "p%s.png" % code)
        with open(out, "wb") as f:
            f.write(buf)
        print("    ✓ %s  %dKB  %.0fs" % (os.path.basename(out), len(buf) // 1024, secs))
        ok.append(code)
        time.sleep(args.sleep)

    print("\n  完成 %d 页%s" % (len(ok), "" if not fail else "，失败：" + ", ".join(fail)))
    if backend == "dry":
        print("  提示词已写到 %s/pNN-prompt.txt，可粘贴到任意生图工具" % out_dir)
    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
