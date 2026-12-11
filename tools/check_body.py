#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_body.py —— 校验交付正文（提交到平台的 3169-v1.md）。

正文与 FAQ 源文件同源但更紧凑：分类标题保留「## 类别（N 问）」，题目标题只留「### QNN」，
问题文本在字段行「- **问题**：…」里。

用法：
  python tools/check_body.py delivery/3169-v1.md

规则：
  chars      正文字符数 < 10000（平台上限）
  ids        Q01–Q30 连续、不重复
  cats       四类计数 8/8/8/6
  fields     每问 5 个字段（问题/标准答复/依据/升级条件/升级岗位）非空；标准答复 ≤ 150 字
  must-cover 5 个必答场景的答复关键句命中

退出码：0 全部通过；1 有未通过项；2 用法或文件错误
"""

import argparse
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

CHARS_LIMIT = 10000
ANSWER_LIMIT = 150
CATS = [('官网线索', 8), ('参观接待', 8), ('报价与合同', 8), ('房态与入驻', 6)]
FIELDS = ['问题', '标准答复', '依据', '升级条件', '升级岗位']
MUST_COVER = [
    ('重复提交', ['线索池会合并', '先看已有跟进记录']),
    ('没有到场', ['标记未到', '24 小时内回访']),
    ('口头承诺', ['不口头承诺', '转报价复核']),
    ('商业计划书', ['不能', '只用于内部评估']),
    ('报价说明', ['AI 输出进复核队列', '不得直接对外发送', 'AI 不计算金额']),
]

CAT_RE = re.compile(r'^##\s+(官网线索|参观接待|报价与合同|房态与入驻)（(\d+)\s*问）$')
ITEM_RE = re.compile(r'^###\s+(Q\d{2})$')
FIELD_RE = re.compile(r'^-\s+\*\*(问题|标准答复|依据|升级条件|升级岗位)\*\*：(.+)$')


def parse(text):
    counts = {}
    blocks = []
    cur = None
    cat = None
    for line in text.split('\n'):
        s = line.strip()
        m = CAT_RE.match(s)
        if m:
            cat = m.group(1)
            counts[cat] = 0
            continue
        m = ITEM_RE.match(s)
        if m:
            cur = {'id': m.group(1), 'cat': cat, 'fields': {}}
            blocks.append(cur)
            if cat:
                counts[cat] = counts.get(cat, 0) + 1
            continue
        m = FIELD_RE.match(s)
        if m and cur is not None:
            cur['fields'][m.group(1)] = m.group(2).strip()
    return blocks, counts


def main():
    ap = argparse.ArgumentParser(description='校验交付正文的结构与字段')
    ap.add_argument('body', help='交付正文 Markdown 路径')
    a = ap.parse_args()
    if not os.path.isfile(a.body):
        print('找不到文件：%s' % a.body, file=sys.stderr)
        return 2
    text = open(a.body, encoding='utf-8-sig').read().replace('\r\n', '\n')
    problems = []
    blocks, counts = parse(text)

    chars = len(text) + 1  # 平台按含末尾换行的字符数计
    chars_ok = chars < CHARS_LIMIT
    if not chars_ok:
        problems.append('正文字符数 %d 超过上限 %d' % (chars, CHARS_LIMIT))
    print('[body] chars=%d limit=%d ok=%s' % (chars, CHARS_LIMIT, str(chars_ok).lower()))

    ids = [b['id'] for b in blocks]
    ids_consecutive = ids == ['Q%02d' % i for i in range(1, len(ids) + 1)]
    if len(blocks) != 30:
        problems.append('合计 %d 问，期望 30 问' % len(blocks))
    if not ids_consecutive:
        problems.append('编号不是 Q01–Q30 的连续序列')

    max_len = 0
    for b in blocks:
        missing = [f for f in FIELDS if not b['fields'].get(f)]
        if missing:
            problems.append('%s 缺字段：%s' % (b['id'], '、'.join(missing)))
        n = len(b['fields'].get('标准答复', ''))
        max_len = max(max_len, n)
        if n > ANSWER_LIMIT:
            problems.append('%s 标准答复 %d 字，超过上限 %d' % (b['id'], n, ANSWER_LIMIT))
    print('[body] total=%d ids_consecutive=%s answers_max=%d'
          % (len(blocks), str(ids_consecutive).lower(), max_len))

    for name, expect in CATS:
        got = counts.get(name, 0)
        if got != expect:
            problems.append('类别 %s 实际 %d 问，期望 %d' % (name, got, expect))
    print('[body] cats=%s' % '/'.join('%s=%d' % (name, counts.get(name, 0)) for name, _ in CATS))

    passed = 0
    for key, phrases in MUST_COVER:
        hit = None
        for b in blocks:
            if key in b['fields'].get('问题', ''):
                hit = b
                break
        if hit is None:
            problems.append('必答场景未命中：%s' % key)
            continue
        lack = [p for p in phrases if p not in hit['fields'].get('标准答复', '')]
        if lack:
            problems.append('%s 缺关键句：%s' % (hit['id'], '、'.join(lack)))
        else:
            passed += 1
    print('[body] must_cover=%d/%d' % (passed, len(MUST_COVER)))

    if problems:
        print('RESULT: FAIL (%d 项)' % len(problems))
        for p in problems:
            print('  - %s' % p)
        return 1
    print('RESULT: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())