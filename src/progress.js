import {changeProgress, db} from './store.js'

const id = /^[A-Za-z0-9_][A-Za-z0-9._:-]*$/
const isId = x => typeof x === 'string' && id.test(x)
const record = x => x !== null && typeof x === 'object' && !Array.isArray(x)
const timestamp = x => Number.isSafeInteger(x) && x >= 0
const compare = (a,b) => a < b ? -1 : a > b ? 1 : 0

function requireField(ok, path) {
  if (!ok) throw new Error('进度字段无效：' + path)
}

export function validateProgress(p, expectedCourse) {
  requireField(record(p), '进度文件')
  requireField(p.schema_version === 1, 'schema_version')
  requireField(isId(p.course_id), 'course_id')
  if (expectedCourse !== undefined && expectedCourse !== p.course_id) throw new Error('该进度文件属于另一门课程。')
  requireField(isId(p.device_id), 'device_id')
  for (const [group, flag] of [['sprint_pool','in_pool'], ['template_mastery','pinned']]) {
    requireField(record(p[group]), group)
    for (const [key, row] of Object.entries(p[group])) {
      requireField(isId(key) && record(row), group + '.' + key)
      requireField(typeof row[flag] === 'boolean' && timestamp(row.updated_at), group + '.' + key)
      if (group === 'sprint_pool'&&row.peak!==undefined) requireField(typeof row.peak==='boolean' && (!row.peak||row.in_pool), group+'.'+key+'.peak')
      if (group === 'sprint_pool') requireField(row.note === undefined || typeof row.note === 'string', group + '.' + key + '.note')
    }
  }
  if(p.grades!==undefined){
    requireField(record(p.grades),'grades')
    for(const [key,row] of Object.entries(p.grades))
      requireField(isId(key)&&record(row)&&['低','中','高'].includes(row.level)&&timestamp(row.updated_at),'grades.'+key)
  }
  requireField(Array.isArray(p.attempts), 'attempts')
  for (const [i,a] of p.attempts.entries()) {
    const field = 'attempts.' + i
    requireField(record(a) && isId(a.attempt_id) && isId(a.item_id), field)
    requireField(timestamp(a.submitted_at), field + '.submitted_at')
    requireField(typeof a.selected === 'string' || (Array.isArray(a.selected) && a.selected.every(x=>typeof x === 'string')), field + '.selected')
    requireField(typeof a.is_correct === 'boolean' || a.is_correct === null, field + '.is_correct')
  }
  return p
}

// 两端时间相同，移出优先。若双方仅修改了提醒，用原文字典序确定同一结果。
function mergeStates(left, right, flag) {
  const keys = [...new Set([...Object.keys(left), ...Object.keys(right)])].sort()
  return Object.fromEntries(keys.map(key => {
    const a = Object.hasOwn(left,key) && left[key]
    const b = Object.hasOwn(right,key) && right[key]
    let winner = a || b
    if (a && b) {
      const order = compare(a.updated_at,b.updated_at) || (flag==='level'?compare(a.level,b.level):compare(Number(b[flag]),Number(a[flag]))) || compare(Number(!!b.peak),Number(!!a.peak)) || compare(a.note || '',b.note || '')
      winner = order >= 0 ? a : b
    }
    const row = {[flag]: winner[flag]}
    if (flag === 'in_pool'&&winner.peak) row.peak=true
    if (flag === 'in_pool') row.note = winner.note || ''
    row.updated_at = winner.updated_at
    return [key,row]
  }))
}

function mergeAttempts(a,b) {
  const rows = new Map()
  for (const entry of [...a,...b]) {
    const {attempt_id,item_id,selected,is_correct,submitted_at} = entry
    const row = {attempt_id,item_id,selected:Array.isArray(selected)?[...selected]:selected,is_correct,submitted_at}
    const prev = rows.get(attempt_id)
    if (!prev || (compare(submitted_at,prev.submitted_at) || compare(JSON.stringify(row),JSON.stringify(prev))) > 0) rows.set(attempt_id,row)
  }
  return [...rows.values()].sort((x,y)=>compare(x.submitted_at,y.submitted_at) || compare(x.attempt_id,y.attempt_id))
}

export function mergeProgress(local, remote) {
  validateProgress(local)
  validateProgress(remote, local.course_id)
  return {
    schema_version: 1,
    course_id: local.course_id,
    device_id: compare(local.device_id,remote.device_id) < 0 ? local.device_id : remote.device_id,
    sprint_pool: mergeStates(local.sprint_pool,remote.sprint_pool,'in_pool'),
    template_mastery: mergeStates(local.template_mastery,remote.template_mastery,'pinned'),
    ...(local.grades||remote.grades?{grades:mergeStates(local.grades||{},remote.grades||{},'level')}:{}),
    attempts: mergeAttempts(local.attempts,remote.attempts),
  }
}

export function mergeIntoCourse(remote, expectedCourseId, markPending = false) {
  validateProgress(remote, expectedCourseId)
  return db.transaction('rw', db.manifests, db.progress, db.settings, async () => {
    if (!(await db.manifests.get(remote.course_id))) throw new Error('请先导入这门课程的 .frev 文件。')
    return changeProgress(remote.course_id, local => {
      const merged = mergeProgress(local,remote)
      merged.device_id = local.device_id
      Object.assign(local,merged)
    }, markPending)
  })
}
