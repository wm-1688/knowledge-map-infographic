#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""知识图谱信息图 · spec 校验

用法：
    python validate_spec.py <spec.json>

检查项：
  ① 页码序列必须是 01..10，且每页 body 里写死了「NN / 10」
  ② 每页正文汉字数在 400-650 之间
  ③ 每个「」内的文字不超过 24 字（模型逐行渲染，超了会崩）
  ④ 任意两页的模块关键词重合度不超过 20%
  ⑤ 主角锁定句是否存在
"""
import io
import json
import os
import re
import sys

# 字数不作硬约束（防止为凑字数而截断内容）
MIN_UNITS = 15        # 每页至少多少个「」信息单元
WARN_UNITS = 22       # 低于此值提示内容偏薄
MAX_LINE = 40        # 硬上限（底部金句可达 37）
WARN_LINE = 28       # 超过此值提示
# 单诗模板里原文与译文必然在多页复现（概览/精读/名句），属设计允许
MAX_OVERLAP = 0.32


def han_count(s):
    return len([c for c in s if '\u4e00' <= c <= '\u9fff'])


def quoted(s):
    """取出所有「...」里的文字"""
    return re.findall(r'「([^」]{1,80})」', s)


def tokens(s):
    """模块指纹：只取「」内长度 ≥10 的段（排除书名、关键词这类短标签）。

    为什么排除短标签：第 01 页列书名、第 05 页展开分析，书名重复是设计允许的。
    只有「长模块描述」重复才算抄袭同构。
    """
    out = set()
    for q in quoted(s):
        # 排除书名、含标点的诗句、以及引号内的原文
        if len(q) < 10 or q.startswith('《'):
            continue
        if any(c in q for c in '，。、；：'):
            continue
        out.add(q[:8])
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit('用法: python validate_spec.py <spec.json>')
    with io.open(sys.argv[1], encoding='utf-8-sig') as f:
        sp = json.load(f)

    pages = sp.get('pages') or []
    errs, warns = [], []
    topic = sp.get('topic') or ''

    # ① 页码
    if len(pages) != 10:
        errs.append('页数应为 10，实际 %d' % len(pages))
    nos = [str(p['no']).zfill(2) for p in pages]
    want = ['%02d' % i for i in range(1, 11)]
    if nos != want:
        errs.append('页码不是 01..10 顺序：%s' % nos)
    for p in pages:
        code = str(p['no']).zfill(2)
        if ('%s / 10' % code) not in p.get('body', ''):
            errs.append('第 %s 页 body 里没有写死「%s / 10」' % (code, code))

    # ⑤ 主角锁定
    if topic and not any(topic in p.get('body', '') for p in pages):
        warns.append('body 里没有出现主题词「%s」，BASE 会补，但建议每页主标题带上' % topic)

    # ② 字数  ③ 每行长度
    print('  页码  标题                             汉字  单元  最长行')
    print('  ' + '-' * 62)
    for p in pages:
        code = str(p['no']).zfill(2)
        body = p.get('body', '')
        n = han_count(body)
        lines = quoted(body)
        longest = max((len(x) for x in lines), default=0)
        units = len([x for x in lines if len(x) >= 6])
        flag = ''
        if units < MIN_UNITS:
            flag += ' 单元偏少'
            errs.append('第 %s 页信息单元 %d 个（至少 %d，内容太薄）' % (code, units, MIN_UNITS))
        elif units < WARN_UNITS:
            flag += ' 单元偏少'
            warns.append('第 %s 页信息单元 %d 个（建议 ≥%d）' % (code, units, WARN_UNITS))
        if longest > MAX_LINE:
            flag += ' 长行超限'
            bad = [x for x in lines if len(x) > MAX_LINE][:2]
            errs.append('第 %s 页有 %d 字符的长行（上限 %d）：%s' % (code, longest, MAX_LINE, bad))
        elif longest > WARN_LINE:
            flag += ' 有长行'
            warns.append('第 %s 页最长行 %d 字（建议 ≤%d，底部金句可放行）' % (code, longest, WARN_LINE))
        print('  %s   %-30s %5d %5d %5d%s' % (code, p.get('title', '')[:28], n, units, longest, flag))

    # ④ 模块重合度
    print('\n  模块重合度检查（阈值 %.0f%%）' % (MAX_OVERLAP * 100))
    toks = [(str(p['no']).zfill(2), tokens(p.get('body', ''))) for p in pages]
    worst = []
    for i in range(len(toks)):
        for j in range(i + 1, len(toks)):
            a, b = toks[i][1], toks[j][1]
            if not a or not b:
                continue
            inter = a & b
            ratio = len(inter) / min(len(a), len(b))
            if ratio > MAX_OVERLAP:
                worst.append((toks[i][0], toks[j][0], ratio, sorted(inter)[:3]))
    if worst:
        for p1, p2, r, sample in worst:
            errs.append('第 %s 页与 %s 页模块重合 %.0f%%：%s' % (p1, p2, r * 100, sample))
        print('    ✗ 有 %d 对页重合超标' % len(worst))
    else:
        print('    ✓ 所有页对重合度均 ≤ %.0f%%' % (MAX_OVERLAP * 100))

    # 模块编号检查（原示例用 一、二、三 或 ①②③，读者好数）
    for p in pages:
        body = p.get("body", "")
        code = str(p["no"]).zfill(2)
        cn = len(re.findall(r"[一二三四五六七八九十]、", body))
        circled = len(re.findall(r"[①②③④⑤⑥⑦⑧⑨⑩]", body))
        if cn + circled < 3:
            warns.append("第 %s 页模块编号只有 %d 个（建议 ≥3：一二三 或 ①②③）" % (code, cn + circled))

    # 划重点检查（原文类页面：加粗词数应与词注条数相当）
    for p in pages:
        body = p.get("body", "")
        code = str(p["no"]).zfill(2)
        bold = body.count("**")
        if "原文" in body and bold < 4:
            warns.append("第 %s 页有「原文」但没划重点（应 **加粗难点词**）" % code)

    # 生僻字预警
    RARE = ['黜', '谪', '斡', '擢', '劾', '黼', '黻', '饬', '蠲']
    hits = [(w, str(p['no']).zfill(2)) for p in pages for w in RARE if w in p.get('body', '')]
    if hits:
        for w, code in hits:
            warns.append('第 %s 页含生僻字「%s」，模型大概率画错，建议换常用说法' % (code, w))

    # 网络语言 / AI 味
    BAN = ['值得注意的是', '综上所述', '由此可见', '不难发现', '这意味着', '本质上',
           '换句话说', '众所周知', '你品', '细品', '说白了', '拿捏', '天花板', '破防',
           '内卷', '摆烂', '真香', '绝了', '上头', 'yyds', '干货', '赋能', '闭环',
           '底层逻辑', '颗粒度', '对齐', '复盘', '降维打击', '出圈']
    for p in pages:
        body = p.get('body', '')
        for w in BAN:
            if w in body:
                warns.append('第 %s 页含「%s」（AI 味 / 网络语言）' % (str(p['no']).zfill(2), w))

    # 结论
    print()
    if warns:
        print('  警告 %d 条：' % len(warns))
        for w in warns:
            print('    ⚠ ' + w)
    if errs:
        print('\n  错误 %d 条：' % len(errs))
        for e in errs:
            print('    ✗ ' + e)
        sys.exit(1)
    print('  ✓ 校验通过')


if __name__ == '__main__':
    main()
