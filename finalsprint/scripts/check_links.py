"""按播放器顺序生成或核对独立审读清单。"""
import argparse
import csv
import hashlib
import json
from order_lessons import plan
from pathlib import Path

HEADER = ['内容指纹', '编号', '专题', '知识点', '解释', '机制', '边界', '换情境自测', '与前项的联系', '结论']

def rows(course):
    cards = course['concept_cards'] + course['contrast_matrices'] + course['derivation_chains']
    scheduled = any('sequence' in c for c in cards)
    if scheduled:
        cards = plan(course)
    quizzes = {q['id']: q for q in course['quiz_items']}
    def walk(parent):
        children = [n for n in course['outline_nodes'] if n.get('parent_id') == parent]
        for node in sorted(children, key=lambda n:n['order']):
            for c in cards:
                if c['node_id'] != node['id']:
                    continue
                lesson = c['lesson']
                data = [node, c, [quizzes[q] for q in lesson['quiz_ids']]]
                digest = hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
                title = c.get('term') or c['title']
                if scheduled:
                    seq = c['sequence']
                    title = f"{seq['position']}. {title}（前置 {'、'.join(seq['requires']) or '无'}）{seq['reason']}"
                if c.get('prompt'):
                    title += ' ｜ 闪卡正面 ' + c['prompt']
                yield [digest,c['id'],node['title'],title,
                       ' / '.join(c.get('recall', [])) or c.get('definition') or c.get('summary') or str(c['steps']),
                       lesson['principle'],lesson['boundary'],
                       ' / '.join(g['check']+' '+g['answer'] for g in lesson['goals'])]
            yield from walk(node['id'])
    result = list(walk(None))
    if not result or len(result) != len(cards):
        raise ValueError('目录不完整')
    return result

def verify(expected, actual):
    if len(actual) != len(expected) or not expected:
        raise ValueError('审读条目数量不符')
    seen = set()
    for item, row in zip(expected,actual):
        if (row[:-2] != item or row[-1] != '通过' or not row[-2].strip()
                or row[-2].strip() in seen):
            raise ValueError(item[1]+' 关系缺失、重复、内容变动或尚未通过，需复核')
        seen.add(row[-2].strip())

def audit(course, sheet):
    with sheet.open(encoding='utf-8-sig',newline='') as f:
        reader = csv.reader(f,delimiter='\t')
        if next(reader,None) != HEADER:
            raise ValueError('清单表头不符')
        verify(rows(course),list(reader))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('course',type=Path)
    parser.add_argument('sheet',type=Path)
    parser.add_argument('--init',action='store_true')
    args = parser.parse_args()
    from validate_and_pack import normalized, parse_json
    expected = rows(normalized(parse_json(args.course.read_text(encoding='utf-8-sig'))))
    with args.sheet.open('x' if args.init else 'r',encoding='utf-8-sig',newline='') as f:
        if args.init:
            csv.writer(f,delimiter='\t').writerows([HEADER]+[r+['',''] for r in expected])
        else:
            reader = csv.reader(f,delimiter='\t')
            if next(reader,None) != HEADER:
                raise ValueError('清单表头不符')
            verify(expected,list(reader))
    print('已生成' if args.init else '已核对',len(expected),'项')
