"""编写正文前排定知识单元。仅写新的计划文件，不改输入或稳定 ID。"""
import argparse
import heapq
import json
from pathlib import Path

GROUPS = ('concept_cards', 'contrast_matrices', 'derivation_chains')
LEVEL = {'概念': 0, '机制': 1, '辨析': 2, '操作': 2, '算法': 2, '综合应用': 3}


def plan(course, *, assign=False):
    nodes = {}
    children = {None: []}
    slots = set()
    for node in course['outline_nodes']:
        key = node['id']
        parent = node['parent_id']
        slot = parent, node['order']
        if not key or key in nodes or slot in slots or type(slot[1]) is not int:
            raise ValueError(f'{key}：专题 ID 或同级顺序重复、无效')
        nodes[key] = node
        slots.add(slot)
        children.setdefault(parent, []).append(key)
    stack = []
    order = []
    def push(parent):
        stack.extend(sorted(children.get(parent, []), key=lambda k:nodes[k]['order'], reverse=True))
    push(None)
    while stack:
        order.append(stack.pop())
        push(order[-1])
    if len(order) != len(nodes):
        raise ValueError('专题缺少父节点或存在循环')

    cards = {}
    by_node = {n: [] for n in nodes}
    for group in GROUPS:
        for card in course[group]:
            key = card['id']
            if key in cards or key in nodes or card['node_id'] not in nodes:
                raise ValueError(f'{key}：知识点 ID 重复或专题不存在')
            seq = card.get('sequence')
            if not isinstance(seq, dict) or not isinstance(seq.get('requires'), list):
                raise ValueError(f'{key}：缺少 sequence 或前置列表 requires')
            if not isinstance(seq.get('reason'), str) or not seq['reason'].strip():
                raise ValueError(f'{key}：缺少排序依据 reason')
            if type(seq.get('source_order')) is not int or seq['source_order'] < 1:
                raise ValueError(f'{key}：source_order 必须是正整数')
            kind = card.get('lesson', {}).get('kind')
            if kind not in LEVEL:
                raise ValueError(f'{key}：缺少有效的 lesson.kind')
            if kind == '综合应用' and not seq['requires']:
                raise ValueError(f'{key}：综合应用须指明所用基础')
            cards[key] = card
            by_node[card['node_id']].append(key)
    if not cards:
        raise ValueError('缺少知识单元')

    def priority(key):
        c = cards[key]
        return LEVEL[c['lesson']['kind']], c['sequence']['source_order'], key

    done = []
    completed = set()
    for node in order:
        keys = by_node[node]
        pending = dict.fromkeys(keys, 0)
        followers = {k: [] for k in keys}
        for key in keys:
            req = cards[key]['sequence']['requires']
            if key in req or len(set(req)) != len(req):
                raise ValueError(f'{key}：依赖自身或重复前置')
            for previous in req:
                if previous not in cards:
                    raise ValueError(f'{key}：缺少前置 {previous}')
                if previous in pending:
                    pending[key] += 1
                    followers[previous].append(key)
                elif previous not in completed:
                    raise ValueError(f'{key} 依赖后续专题的 {previous}，调整专题顺序或拆分共同基础')
        ready = [priority(k) for k in keys if pending[k] == 0]
        heapq.heapify(ready)
        while ready:
            key = heapq.heappop(ready)[-1]
            done.append(cards[key])
            completed.add(key)
            for child in followers[key]:
                pending[child] -= 1
                if not pending[child]:
                    heapq.heappush(ready, priority(child))
        blocked = [k for k in keys if pending[k]]
        if blocked:
            raise ValueError(f'{node} 存在循环依赖，受影响项：{blocked}')
    for index, card in enumerate(done, 1):
        seq = card['sequence']
        if assign:
            seq['position'] = index
        elif seq.get('position') != index:
            raise ValueError(f"{card['id']}：全课程顺序应为 {index}，请重新生成并审查计划")
    return done


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('draft', type=Path)
    parser.add_argument('-o', required=True, type=Path)
    args = parser.parse_args()
    try:
        from validate_and_pack import parse_json
        course = parse_json(args.draft.read_text(encoding='utf-8-sig'))
        ordered = plan(course, assign=True)
        with args.o.open('x', encoding='utf-8') as output:
            json.dump(course, output, ensure_ascii=False, indent=2)
        for i, c in enumerate(ordered, 1):
            print(i, c['node_id'], c['id'], c.get('term') or c.get('title'), c['sequence']['reason'])
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))
