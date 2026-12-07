#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把做完的主题沉淀回 skill —— 进化回路

读完一份 spec.json，自动提取「主题类型 + 每页的层名 + 图型 + 单元数」，
追加到 references/layer-design.md 的案例库，并把 spec 复制到 examples/。

用法：
    python record_theme.py <spec.json> --type 现代文
    python record_theme.py <spec.json> --type 古诗 --name "李白《静夜思》"
    python record_theme.py <spec.json> --dry-run      # 只看会写什么，不落盘

跑一次，下次做同类主题就有现成层方案可抄。
"""
import argparse
import io
import json
import os
import re
import shutil

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAYER_MD = os.path.join(SKILL, 'references', 'layer-design.md')
EX_DIR = os.path.join(SKILL, 'examples')

BEGIN = '<!-- RECORDED_THEMES_START -->'
END = '<!-- RECORDED_THEMES_END -->'

# 层名推断：从标题里取「XX：」前面那一段
LAYER_HINT = {
    '导航': '总览', '学习导航': '总览',
    '背景': '① 背景', '作者': '① 背景',
    '原文': '② 文字', '字词': '② 文字', '精读': '② 文字',
    '结构': '③ 结构', '梳理': '③ 结构',
    '意象': '④ 意象', '画面': '④ 意象',
    '意境': '⑤ 意境',
    '手法': '⑥ 手法', '艺术': '⑥ 手法',
    '名句': '⑧ 名句',
    '情感': '⑦ 情感', '主题': '⑦ 情感', '主旨': '⑦ 情感',
    '应用': '⑨ 应用', '考点': '⑨ 应用', '总结': '⑨ 应用', '检测': '⑨ 应用',
}


def infer_layer(title, no):
    if no == '01':
        return '总览'
    for kw, layer in LAYER_HINT.items():
        if kw in title:
            return layer
    return '（待定）'


def units_of(body):
    qs = re.findall(r'「([^」]{1,120})」', body)
    return len([x for x in qs if len(x) >= 6])


def build_block(spec, ttype, name):
    pages = spec.get('pages') or []
    topic = spec.get('topic') or ''
    title_show = name or topic
    date = spec.get('_record_date') or ''

    lines = []
    lines.append('### %s · %s%s' % (ttype, title_show, ('（%s）' % date) if date else ''))
    lines.append('')
    lines.append('| 页 | 层 | 标题 | 图型 | 单元 |')
    lines.append('|---|---|---|---|---|')
    total = 0
    for pg in pages:
        no = str(pg.get('no', '')).zfill(2)
        lay = infer_layer(pg.get('title', ''), no)
        u = units_of(pg.get('body', ''))
        total += u
        lines.append('| %s | %s | %s | %s | %d |' % (
            no, lay, pg.get('title', '')[:24], pg.get('layout', ''), u))
    lines.append('')
    lines.append('**沉淀要点：**')
    lines.append('- 共 %d 页，合计 %d 个信息单元（平均 %.0f/页）' % (
        len(pages), total, total / max(1, len(pages))))
    lines.append('- 图型序列：%s' % ' → '.join(pg.get('layout', '') for pg in pages))
    lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='把主题沉淀回 skill 案例库')
    ap.add_argument('spec', help='spec JSON 路径')
    ap.add_argument('--type', required=True, help='主题类型，如 古诗 / 现代文 / 历史事件')
    ap.add_argument('--name', help='主题显示名，如「李白《静夜思》」，默认取 spec.topic')
    ap.add_argument('--date', help='日期，默认今天')
    ap.add_argument('--dry-run', action='store_true', help='只打印，不落盘')
    args = ap.parse_args()

    with io.open(args.spec, encoding='utf-8-sig') as f:
        spec = json.load(f)

    import datetime
    spec['_record_date'] = args.date or datetime.date.today().isoformat()

    block = build_block(spec, args.type, args.name)

    if args.dry_run:
        print('  将要追加的内容：\n')
        print(block)
        return

    if not os.path.isfile(LAYER_MD):
        raise SystemExit('找不到 %s' % LAYER_MD)

    md = io.open(LAYER_MD, encoding='utf-8').read()
    if BEGIN not in md or END not in md:
        raise SystemExit('layer-design.md 缺少标记 %s / %s' % (BEGIN, END))

    if args.type + ' · ' + (args.name or spec.get('topic', '')) in md:
        print('  ! 该主题已在案例库里，跳过')
        return

    i = md.find(END)
    md = md[:i] + block + '\n' + md[i:]
    io.open(LAYER_MD, 'w', encoding='utf-8', newline='\n').write(md)
    print('  ✓ 已追加到 layer-design.md 案例库')

    # 复制 spec 到 examples/
    os.makedirs(EX_DIR, exist_ok=True)
    base = re.sub(r'[^\w\-]', '-', (args.name or spec.get('topic', 'theme')).lower())
    base = re.sub(r'-{2,}', '-', base).strip('-') or 'theme'
    dst = os.path.join(EX_DIR, base + '.json')
    clean = {k: v for k, v in spec.items() if not k.startswith('_')}
    io.open(dst, 'w', encoding='utf-8', newline='\n').write(
        json.dumps(clean, ensure_ascii=False, indent=2))
    print('  ✓ 已复制 spec 到 examples/%s' % os.path.basename(dst))

    # 统计
    pages = spec.get('pages') or []
    total = sum(units_of(p.get('body', '')) for p in pages)
    print('  ✓ %d 页，%d 个信息单元' % (len(pages), total))


if __name__ == '__main__':
    main()
