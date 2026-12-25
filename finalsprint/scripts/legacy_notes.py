"""读取旧播放器实际展示的章节笔记。json5（Apache-2.0）只解析数据字面量。"""

from pathlib import Path

import json5


def read_literal(path, declaration):
    text = path.read_text(encoding="utf-8")
    start = text.index("= {", text.index(declaration)) + 2
    end = text.index("\n}", start) + 2
    return json5.loads(text[start:end])


def attach_notes(course, old_root):
    src = Path(old_root) / "frontend" / "src"
    notes = read_literal(src / "chapterConceptNotes.ts", "export const conceptNotes:")
    outlines = read_literal(src / "chapterOverview.ts", "const overviews:")
    nodes = {node["id"]: node for node in course["outline_nodes"]}
    for chapter, entries in notes.items():
        root = next(node for node in nodes if node.endswith("-" + chapter) and not nodes[node]["parent_id"])
        prefix = root[:-len(chapter)]
        overview = outlines[chapter]
        for key, note in entries.items():
            ids = overview.get("pointIds", {}).get(key, [key])
            linked = [prefix + key_id for key_id in ids if prefix + key_id in nodes]
            node_id = linked[0] if linked else root
            field = f"{chapter}.{key}"
            base = {
                "id": f"note-{chapter}-{key.lstrip('@')}",
                "node_id": node_id,
                "track": "memory",
                "images": [],
                "source_ref": f"旧版章节图 · chapterConceptNotes.ts · {field}",
                "legacy": {"source_file": "frontend/src/chapterConceptNotes.ts", "key": field,
                           "related_points": linked},
            }
            if isinstance(note, dict):
                dimensions = [
                    {"heading": dimension["heading"], "items": [
                        {"name": item["name"], "diff_point": item["explanation"]}
                        for item in dimension["concepts"]
                    ]}
                    for dimension in note["dimensions"]
                ]
                course["contrast_matrices"].append({
                    **base, "title": note["title"], "dimensions": dimensions, "summary": note["summary"],
                })
            else:
                title = overview["concepts"].get(key) or overview["labels"].get(key) or nodes[node_id]["title"]
                paragraphs = [f"{heading}：{body}" for heading, body in note]
                course["concept_cards"].append({
                    **base, "term": title, "definition": paragraphs[0], "key_points": paragraphs[1:],
                })
