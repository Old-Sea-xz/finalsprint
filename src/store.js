import Dexie from 'dexie'

// Dexie（Apache-2.0）将同一次导入的课程、清单和图片放在一个 IndexedDB 事务中。
export const db = new Dexie(globalThis.finalSprintPreview ? 'FinalSprintPreview'+(globalThis.finalSprintPreviewKey||'') : 'FinalSprint')
db.version(1).stores({
  manifests: '&course_id',
  courses: '&id',
  assets: '[courseId+path],courseId',
  progress: '&course_id',
  settings: '&key',
})

function unpack(file) {
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL('./course-import.js', import.meta.url), {type: 'module'})
    worker.onmessage = ({data}) => {
      worker.terminate()
      if (data.error) reject(Object.assign(new Error(data.error), {invalidZip: data.invalidZip}))
      else resolve(data)
    }
    worker.onerror = event => {
      worker.terminate()
      reject(new Error(event.message || '课程包读取失败'))
    }
    worker.postMessage(file)
  })
}

export async function importCourse(file,guard) {
  const {manifest, course, images} = await unpack(file)
  const courseId = manifest.course_id
  try {
    await db.transaction('rw', db.manifests, db.courses, db.assets, async () => {
      if(guard) guard(manifest,await db.manifests.get(courseId))
      await db.assets.where('courseId').equals(courseId).delete()
      await db.assets.bulkAdd(images)
      await db.courses.put({id: courseId, course})
      await db.manifests.put(manifest)
    })
  } catch (err) {
    if (err.name === 'QuotaExceededError' || err.inner?.name === 'QuotaExceededError') {
      throw new Error('设备存储空间不足，请清理空间后重新导入。')
    }
    throw err
  }
  return {manifest, course}
}

export function deleteCourse(id) {
  return db.transaction('rw', db.manifests, db.courses, db.assets, db.settings, async () => {
    await db.assets.where('courseId').equals(id).delete()
    await db.courses.delete(id)
    await db.manifests.delete(id)
    await setSetting('library-managed',true)
    if(await getSetting('current-course')===id) await db.settings.delete('current-course')
  })
}

export function listCourses() {
  return db.manifests.toArray()
}

export function loadCourse(id) {
  return db.transaction('r', db.manifests, db.courses, async () => {
    const [manifest, row] = await Promise.all([db.manifests.get(id), db.courses.get(id)])
    return row && manifest ? {manifest, course: row.course} : undefined
  })
}

export async function getAsset(courseId, path) {
  return (await db.assets.get([courseId, path]))?.blob
}

export async function getSetting(key) {
  return (await db.settings.get(key))?.value
}

export function setSetting(key, value) {
  return db.settings.put({key, value})
}

async function currentProgress(id) {
  const saved = await db.progress.get(id)
  if (saved) return saved
  let device = await getSetting('device_id')
  if (!device) {
    device = 'dev_' + crypto.randomUUID()
    await setSetting('device_id', device)
  }
  const p = {schema_version: 1, course_id: id, device_id: device, sprint_pool: {}, template_mastery: {}, attempts: []}
  await db.progress.add(p)
  return p
}

export function getProgress(id) {
  return db.transaction('rw', db.progress, db.settings, () => currentProgress(id))
}

export function changeProgress(id, fn, markPending = false) {
  return db.transaction('rw', db.progress, db.settings, async () => {
    const p = await currentProgress(id)
    if(fn(p)===false)return p
    await db.progress.put(p)
    if (markPending) await setSetting('sync-pending:' + id, crypto.randomUUID())
    return p
  })
}
