// 旧记录只有 updated_at。新记录分别合并收藏和备注，仍保留整条记录的时间供旧端读。
const poolAt = entry => entry?.pool_updated_at ?? entry?.updated_at ?? 0
const noteAt = entry => entry?.note_updated_at ?? entry?.updated_at ?? 0

function entry(in_pool, note, poolTime, noteTime, peak = false) {
  const updated_at = Math.max(poolTime, noteTime)
  return {
    in_pool, note, updated_at,
    ...(peak ? {peak:true} : {}),
    ...(poolTime < updated_at ? {pool_updated_at:poolTime} : {}),
    ...(noteTime < updated_at ? {note_updated_at:noteTime} : {})
  }
}

export function editEntry(old, inPool, note, now) {
  const previous = old?.note ?? ''
  const next = [...(note ?? previous)].slice(0,300).join('')
  const time = Math.max(now, (old?.updated_at ?? 0) + 1)
  return entry(inPool, next,
    inPool === !!old?.in_pool ? poolAt(old) : time,
    previous === next ? noteAt(old) : time)
}

export function mergeEntry(a,b) {
  if(!a || !b) {
    const single = a || b
    return entry(single.in_pool, single.note ?? '', poolAt(single), noteAt(single), single.peak)
  }
  // 同刻移除优先。考前旧标记只用于迁移，不跟随无关的备注覆盖。
  const poolOrder = poolAt(a) - poolAt(b) || Number(b.in_pool) - Number(a.in_pool) || Number(!!b.peak) - Number(!!a.peak)
  const pool = poolOrder >= 0 ? a : b
  const note = noteAt(a) === noteAt(b)
    ? ((a.note ?? '') >= (b.note ?? '') ? a : b)
    : (noteAt(a) > noteAt(b) ? a : b)
  return entry(pool.in_pool,note.note ?? '',poolAt(pool),noteAt(note),pool.peak)
}
