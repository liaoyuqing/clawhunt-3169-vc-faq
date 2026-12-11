#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_faq.py —— 校验招商顾问 FAQ 的结构、字段与必答场景覆盖。

用法：
  python tools/check_faq.py 招商顾问FAQ.md --all
  python tools/check_faq.py 招商顾问FAQ.md --rules count
  python tools/check_faq.py 招商顾问FAQ.md --rules fields --csv evidence/faq-fields.csv
  python tools/check_faq.py 招商顾问FAQ.md --rules must-cover

规则：
  count      30 问、4 类 8/8/8/6、编号 Q01-Q30 唯一且连续、类内归属正确
  fields     每问 5 个字段非空；标准答复不超过 150 字；禁用措辞；升级岗位在角色白名单内
  must-cover 5 个必答场景，逐条校验答复关键句

退出码：0 全部通过；1 有未通过项；2 用法或文件错误
"""

import argparse
import csv
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

CATEGORIES = [
    ('官网线索', 'official', 8),
    ('参观接待', 'visit', 8),
    ('报价与合同', 'quote', 8),
    ('房态与入驻', 'space', 6),
]
FIELDS = ['问题', '标准答复', '依据', '升级条件', '升级岗位']
LIMIT = 150

# 面向客户的答复里不允许出现的含糊措辞（价格与承诺类）
BANNED = [
    '大概', '可能', '原则上', '尽量', '视情况', '差不多',
    '估计', '酌情', '看情况', '再说', '随便', '应该没问题',
]

# 升级岗位只允许角色名，不写人名
ROLES = [
    '招商主管', '招商经理', '招商总监', '空间运营负责人',
    '客户成功', '法务合规', '财务复核', '平台运营负责人',
]

# 5 个必答场景：问题匹配条件 + 答复必须包含的关键句
MUST_COVER = [
    {
        'name': '同一企业官网重复提交入会申请',
        'question_any': ['重复提交'],
        'answer_all': ['线索池会合并', '先看已有跟进记录'],
    },
    {
        'name': '预约访客未到场',
        'question_any': ['没有到场'],
        'answer_all': ['标记未到', '24 小时内回访'],
    },
    {
        'name': '客户要求口头承诺折扣',
        'question_any': ['口头承诺'],
        'answer_all': ['不口头承诺', '转报价复核'],
    },
    {
        'name': '入会申请商业计划书能否转发',
        'question_any': ['商业计划书'],
        'answer_all': ['不能', '只用于内部评估'],
    },
    {
        'name': '招商助理生成的报价说明能否直接发客户',
        'question_any': ['报价说明'],
        'answer_all': ['AI 输出进复核队列', '不得直接对外发送', 'AI 不计算金额'],
    },
]

ITEM_RE = re.compile(r'^###\s+(Q\d{2})\s+(.+)$')
CAT_RE = re.compile(r'^##\s+(\S+)（(\d+)\s*问）$')
FIELD_RE = re.compile(r'^-\s+\*\*(问题|标准答复|依据|升级条件|升级岗位)\*\*：(.+)$')


def parse(path):
    text = open(path, encoding='utf-8-sig').read().replace('\r\n', '\n')
    items = []
    declared = {}
    cur = None
    cat = None
    for line in text.split('\n'):
        s = line.strip()
        m = CAT_RE.match(s)
        if m:
            cat = m.group(1)
            declared[cat] = int(m.group(2))
            continue
        m = ITEM_RE.match(s)
        if m:
            cur = {'id': m.group(1), 'title': m.group(2).strip(), 'cat': cat, 'fields': {}}
            items.append(cur)
            continue
        m = FIELD_RE.match(s)
        if m and cur is not None:
            cur['fields'][m.group(1)] = m.group(2).strip()
    return items, declared


def rule_count(items, declared, problems):
    total = len(items)
    counts = {}
    for name, key, expect in CATEGORIES:
        counts[key] = sum(1 for it in items if it['cat'] == name)
        if counts[key] != expect:
            problems.append('类别 %s 数量 %d，期望 %d' % (name, counts[key], expect))
        declared_n = declared.get(name)
        if declared_n is not None and declared_n != counts[key]:
            problems.append('类别 %s 标题声明 %d 条，实际 %d 条' % (name, declared_n, counts[key]))
    ids = [it['id'] for it in items]
    ids_unique = len(set(ids)) == len(ids)
    ids_consecutive = ids == ['Q%02d' % i for i in range(1, len(ids) + 1)]
    if not ids_unique:
        problems.append('编号存在重复')
    if not ids_consecutive:
        problems.append('编号未按 Q01 起的连续序列排列')
    if total != 30:
        problems.append('合计 %d 问，期望 30 问' % total)
    print('[count] total=%d official=%d visit=%d quote=%d space=%d ids_unique=%s ids_consecutive=%s'
          % (total, counts['official'], counts['visit'], counts['quote'], counts['space'],
             str(ids_unique).lower(), str(ids_consecutive).lower()))


def rule_fields(items, problems, csv_path):
    rows = []
    rows.append(['题号', '类别', '答复字数', '问题', '标准答复', '依据', '升级条件', '升级岗位'])
    max_len = 0
    ok = 0
    banned_hits = []
    for it in items:
        fields = it['fields']
        missing = [f for f in FIELDS if not fields.get(f)]
        answer = fields.get('标准答复', '')
        n = len(answer)
        max_len = max(max_len, n)
        role = fields.get('升级岗位', '')
        if missing:
            problems.append('%s 缺少字段：%s' % (it['id'], '、'.join(missing)))
        else:
            ok += 1
        if n > LIMIT:
            problems.append('%s 标准答复 %d 字，超过上限 %d' % (it['id'], n, LIMIT))
        for w in BANNED:
            if w in answer:
                banned_hits.append('%s:%s' % (it['id'], w))
        if role and role not in ROLES:
            problems.append('%s 升级岗位「%s」不在角色白名单内' % (it['id'], role))
        rows.append([
            it['id'], it['cat'], n,
            '1' if fields.get('问题') else '0',
            '1' if fields.get('标准答复') else '0',
            '1' if fields.get('依据') else '0',
            '1' if fields.get('升级条件') else '0',
            '1' if fields.get('升级岗位') else '0',
        ])

    print('[fields] questions=%d fields_ok=%d/%d answers_max=%d limit=%d banned=%d'
          % (len(items), ok, len(items), max_len, LIMIT, len(banned_hits)))
    if banned_hits:
        problems.append('禁用措辞命中：%s' % '; '.join(banned_hits))
    if csv_path:
        parent = os.path.dirname(csv_path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
            csv.writer(f).writerows(rows)
        print('[fields.csv] %s rows=%d' % (csv_path, len(rows) - 1))


def rule_must_cover(items, problems):
    passed = 0
    for i, sc in enumerate(MUST_COVER, 1):
        hit = None
        for it in items:
            q = it['fields'].get('问题', '')
            if any(k in q for k in sc['question_any']):
                hit = it
                break
        if hit is None:
            print('[must] #%d %s -> 未找到对应条目 FAIL' % (i, sc['name']))
            problems.append('必答场景缺失：#%d %s' % (i, sc['name']))
            continue
        answer = hit['fields'].get('标准答复', '')
        found = [k for k in sc['answer_all'] if k in answer]
        if len(found) == len(sc['answer_all']):
            passed += 1
            print('[must] #%d %s -> %s 关键句 %d/%d PASS'
                  % (i, sc['name'], hit['id'], len(found), len(sc['answer_all'])))
        else:
            lack = [k for k in sc['answer_all'] if k not in answer]
            print('[must] #%d %s -> %s 关键句 %d/%d FAIL 缺：%s'
                  % (i, sc['name'], hit['id'], len(found), len(sc['answer_all']), '、'.join(lack)))
            problems.append('%s 缺少关键句：%s' % (hit['id'], '、'.join(lack)))
    print('[must] must_cover=%d/%d' % (passed, len(MUST_COVER)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('faq', help='FAQ Markdown 文件路径')
    ap.add_argument('--rules', default='all',
                    choices=['all', 'count', 'fields', 'must-cover'])
    ap.add_argument('--csv', default=None, help='字段明细 CSV 输出路径')
    ap.add_argument('--limit', type=int, default=LIMIT, help='答复字数上限')
    ap.add_argument('--all', action='store_true', help='等价于 --rules all')
    a = ap.parse_args()
    if a.all:
        a.rules = 'all'
    if not os.path.isfile(a.faq):
        print('找不到文件：%s' % a.faq, file=sys.stderr)
        return 2
    items, declared = parse(a.faq)
    problems = []
    if a.rules in ('all', 'count'):
        rule_count(items, declared, problems)
    if a.rules in ('all', 'fields'):
        rule_fields(items, problems, a.csv)
    if a.rules in ('all', 'must-cover'):
        rule_must_cover(items, problems)
    if problems:
        print('RESULT: FAIL (%d 项)' % len(problems))
        for p in problems:
            print('  - %s' % p)
        return 1
    print('RESULT: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())