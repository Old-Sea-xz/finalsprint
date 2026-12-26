import {examIds} from './exam'
import {orderedCards,selfTest} from './sprint.js'
import Ajv from 'ajv'
import {FlateErrorCode, unzipSync} from 'fflate'
import schema from '../finalsprint/references/frev_schema_v1.json'

// Ajv（MIT）直接读取编译器的协议，fflate（MIT）在工作线程中解包。
const ajv = new Ajv({strict: false, formats: {'date-time': value => /^\d{4}-\d{2}-\d{2}T.+(?:Z|[+-]\d{2}:\d{2})$/i.test(value) && Number.isFinite(Date.parse(value))}})
const courseRules = ajv.compile(schema)
const manifestRules = ajv.compile({$ref: '#/definitions/manifest', definitions: schema.definitions})
const validImagePath = new RegExp(schema.definitions.assetPath.pattern)
const maxExpanded = 1024 ** 3
const decoder = new TextDecoder('utf-8', {fatal: true})

function fail(message) {
  throw new Error(message)
}

function check(rules, value, name) {
  if (!rules(value)) {
    const e = rules.errors[0]
    fail(name + (e.instancePath || '') + ' 字段不符合课程格式。' + (e.params.missingProperty || ''))
  }
}

function inspectLinks(course, has) {
  const seen = new Set()
  const nodes = new Map(course.outline_nodes.map(n => [n.id, n.parent_id]))
  const templates = new Set(course.derivation_chains.map(n => n.id))
  const quizzes = new Set(course.quiz_items.map(n => n.id))
  const checkedParents = new Set()
  for (const group of schema.required) {
    for (const item of course[group]) {
      if (seen.has(item.id)) fail('课程包有重复条目编号。' + item.id)
      seen.add(item.id)
      if (item.lesson?.quiz_ids?.some(id => !quizzes.has(id))) fail("找不到知识点的关联题。"+item.id)
      if (item.node_id && !nodes.has(item.node_id)) fail('找不到考纲节点。' + item.node_id)
      if (item.linked_template_id && !templates.has(item.linked_template_id)) fail('找不到关联模板。' + item.linked_template_id)
      if (item.worked_example_ref && !quizzes.has(item.worked_example_ref)) fail('找不到模板例题。' + item.worked_example_ref)
      for (const image of item.images || []) if (!has(image.path)) fail('找不到课程图片。' + image.path)
      if(item.q_type){
        if(item.drawing&&(item.q_type.startsWith("mcq_")||!item.solution_images?.length))fail("作图题需为非选择题并提供独立参考图。")
        const visible=new Set((item.images||[]).map(image=>image.path))
        for(const image of item.solution_images||[]){
          if(!has(image.path)||visible.has(image.path))fail('答案图缺失或与题图重复。'+item.id)
        }
      }
      if (item.q_type === 'calculation' && item.track !== 'compute') fail('计算题缺少计算轨标记。' + item.id)
      if (item.q_type?.startsWith('mcq_') && item.answer !== null) {
        const single = item.q_type === 'mcq_single'
        const letters = Array.isArray(item.answer) ? item.answer : [item.answer]
        if (single !== (typeof item.answer === 'string') || new Set(letters).size !== letters.length ||
            !letters.every(l => /^[A-Z]$/.test(l) && l.charCodeAt(0)-65 < item.options.length)) {
          fail('选择题答案与选项不符。' + item.id)
        }
      }
      if (group === 'outline_nodes') {
        const chain = new Set()
        let parent = item.id
        while (parent !== null && !checkedParents.has(parent)) {
          if (!nodes.has(parent) || chain.has(parent)) fail('考纲上级节点缺失或循环。' + item.id)
          chain.add(parent)
          parent = nodes.get(parent)
        }
        for (const id of chain) checkedParents.add(id)
      }
    }
  }
  for(const card of orderedCards(course)) {
    for(const g of card.lesson?.goals || []) {
      const key=selfTest(card,g).id
      if(seen.has(key)) fail('自测编号与其他条目冲突。'+key)
      seen.add(key)
    }
  }
  for (const doc of Object.values(course.legacy?.documents || {})) {
    for (const field of ['pages', 'embedded_images', 'original_previews']) {
      for (const img of Object.values(doc[field] || {})) if (!has(img.path)) fail('找不到资料原图。' + img.path)
    }
  }
}

function mimeType(path, data) {
  const ext = path.split('.').pop()
  const head = String.fromCharCode(...data.subarray(0, 12))
  const valid = ext === 'png' ? head.startsWith('\x89PNG\r\n\x1a\n') :
    ext === 'webp' ? head.startsWith('RIFF') && head.slice(8) === 'WEBP' :
    ext === 'gif' ? /^GIF8[79]a/.test(head) : head.startsWith('\xff\xd8\xff')
  if (!valid) fail('图片内容与格式不符。' + path)
  return 'image/' + (ext === 'jpg' ? 'jpeg' : ext)
}

function readJSON(bytes, name) {
  try { return JSON.parse(decoder.decode(bytes)) }
  catch { fail(name + ' 不是有效的 UTF-8 JSON。') }
}

async function decodeCourse(file) {
  if (!(file instanceof Blob) || file.size > maxExpanded) fail('请选择有效的 .frev 课程包。')
  const names = new Set()
  let total = 0
  const files = unzipSync(new Uint8Array(await file.arrayBuffer()), {filter({name, originalSize}) {
    if (names.has(name)) fail('课程包有重复文件。' + name)
    if (name !== 'course.json' && name !== 'manifest.json' && !validImagePath.test(name)) fail('课程包有无效路径。' + name)
    names.add(name)
    total += originalSize
    if (total > maxExpanded) fail('课程包展开超过 1 GiB。')
    return true
  }})
  if (!names.has('manifest.json') || !names.has('course.json')) fail('课程包缺少清单或课程内容。')
  const manifest = readJSON(files['manifest.json'], 'manifest.json')
  check(manifestRules, manifest, 'manifest.json')
  if (Object.keys(manifest.files).length !== names.size - 1) fail('文件清单和课程包数量不符。')
  const images = []
  for (const name of names) {
    if (name === 'manifest.json') continue
    const data = files[name]
    const expected = Object.hasOwn(manifest.files, name) && manifest.files[name]
    if (!expected) fail('清单中缺少文件。' + name)
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', data))
    const hex = Array.from(digest, b => b.toString(16).padStart(2, '0')).join('')
    if (hex !== expected) fail('文件内容与课程清单不符。' + name)
    if (name !== 'course.json') {
      images.push({courseId: manifest.course_id, path: name, blob: new Blob([data], {type: mimeType(name, data)})})
      delete files[name]
    }
  }
  const course = readJSON(files['course.json'], 'course.json')
  check(courseRules, course, 'course.json')
  inspectLinks(course, name => names.has(name))
  examIds(course)
  const sections = new Set()
  for(const section of manifest.player?.sections || []) {
    if(sections.has(section.id) || (section.node_id && !course.outline_nodes.some(n=>n.id===section.node_id))) fail('课程模块编号冲突或专题不存在')
    sections.add(section.id)
    if(section.blocks.some(b=>b.kind==='table' && b.rows.some(r=>r.length!==b.headers.length))) fail('课程模块表格列数不一致')
  }
  const counts = {nodes: course.outline_nodes.length, templates: course.derivation_chains.length, quizzes: course.quiz_items.length}
  if (Object.entries(counts).some(([key, n]) => manifest.counts[key] !== n)) fail('课程条目数与清单不符。')
  for (const track of ['compute', 'memory']) {
    const n = course.quiz_items.filter(q => q.track === track).length
    const expected = counts.quizzes ? n / counts.quizzes : 0
    if (Math.abs(manifest.track_ratio[track] - expected) > 0.00000051) fail('双轨比例与清单不符。')
  }
  return {manifest, course, images}
}

self.onmessage = async ({data}) => {
  try { self.postMessage(await decodeCourse(data)) }
  catch (err) {
    const invalidZip = err.code === FlateErrorCode.InvalidZipData
    self.postMessage({invalidZip, error: invalidZip ? '课程包损坏或下载不完整，请重新获取 .frev 文件。' : err.message || '课程包导入失败。'})
  }
}
