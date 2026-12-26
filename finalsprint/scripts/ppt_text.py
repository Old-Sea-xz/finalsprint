"""Read legacy PowerPoint text in active slide order. Never execute OLE content."""
from struct import unpack_from


def record(data, offset, kind=None):
    version, tag, size = unpack_from("<HHI", data, offset)
    end = offset + 8 + size
    if end > len(data) or (kind is not None and tag != kind):
        raise ValueError("PPT 记录越界或类型错误")
    return version, tag, data[offset+8:end]


def records(data, recursive=False, depth=0):
    if depth > 40:
        raise ValueError("PPT 嵌套过深")
    offset = 0
    while offset < len(data):
        version, tag, body = record(data, offset)
        offset += len(body) + 8
        yield version, tag, body
        if recursive and version & 15 == 15:
            yield from records(body, True, depth+1)


def slides(path):
    import olefile
    with olefile.OleFileIO(str(path)) as ole:
        if ole.get_size("PowerPoint Document") > 256*1024*1024 or ole.get_size("Current User") > 65536:
            raise ValueError("PPT 数据流超限")
        data = memoryview(ole.openstream("PowerPoint Document").read())
        edit, = unpack_from("<I", ole.openstream("Current User").read(), 16)
    refs, seen = {}, set()
    while edit:
        if edit in seen or len(seen) >= 2048:
            raise ValueError("PPT 修订链异常")
        seen.add(edit)
        edit, directory, doc = unpack_from("<III", record(data, edit, 4085)[2], 8)
        if len(seen) == 1:
            active = doc
        body = record(data, directory, 6002)[2]
        pos = 0
        while pos < len(body):
            header, = unpack_from("<I", body, pos)
            pos += 4
            for j in range(header >> 20):
                refs.setdefault((header & 0xfffff)+j, unpack_from("<I", body, pos)[0])
                pos += 4
    if not seen or active not in refs:
        raise ValueError("缺失 PPT 活动文档")
    parts = []
    for v, t, content in records(record(data, refs[active], 1000)[2]):
        if t != 4080 or v >> 4:
            continue
        for _, tag, atom in records(content):
            if tag == 1011:
                ref, = unpack_from("<I", atom)
                slide = record(data, refs[ref], 1006)[2]
                parts.append([])
                for _, k, x in records(slide, True):
                    if k in (4000, 4008):
                        parts[-1].append(bytes(x).decode("utf-16-le" if k == 4000 else "latin1"))
            elif tag in (4000, 4008) and parts:
                parts[-1].append(bytes(atom).decode("utf-16-le" if tag == 4000 else "latin1"))
    if not parts:
        raise ValueError("PPT 中没有活动幻灯片")
    result = []
    for page, strings in enumerate(parts, 1):
        text = "\n".join(strings).replace("\r", "\n").replace("\v", "\n").strip()
        result.append(dict(page=page, text=text, visual="partial", unresolved=["旧版 PPT 图形未还原"]))
    return result, [dict(page=x["page"], reasons=x["unresolved"], result="仅提取文字") for x in result]
