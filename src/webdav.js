import {db, getProgress} from './store.js'
import {mergeIntoCourse, mergeProgress, validateProgress} from './progress.js'

export const DEFAULT_DAV_PROXY = import.meta.env?.VITE_DAV_PROXY_URL || ''
const folder = '/dav/FinalSprint/'
const strongTag = /^"[\x21\x23-\x7e\x80-\xff]*"$/

function connection(config = {}) {
  let url
  try { url = new URL(config.proxyUrl || DEFAULT_DAV_PROXY) } catch { throw new Error('请先设置同步服务域名。') }
  if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash || !['/', '/dav', '/dav/'].includes(url.pathname)) {
    throw new Error('请输入同步服务的 HTTPS 域名。')
  }
  if (!config.account || !config.password || config.account.includes(':')) throw new Error('请填写坚果云账号和应用密码。')
  const bytes = new TextEncoder().encode(config.account.trim() + ':' + config.password)
  const auth = 'Basic ' + btoa(Array.from(bytes,b => String.fromCharCode(b)).join(''))
  return async (path, method, extra = {}) => {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 25000)
    try {
      const res = await fetch(url.origin + path, {
        ...extra, method, headers: {Authorization: auth, ...extra.headers},
        redirect: 'error', credentials: 'omit', cache: 'no-store', signal: controller.signal,
      })
      if ([401,403].includes(res.status)) throw new Error('坚果云拒绝访问，请核对账号、应用密码和服务域名。')
      return res
    } catch (err) {
      if (err.name === 'AbortError') throw new Error('同步请求超时，本机进度已保留。')
      if (err instanceof TypeError) throw new Error('连接同步服务失败，请检查网络和服务域名。')
      throw err
    } finally { clearTimeout(timer) }
  }
}

function requireStatus(res, allowed) {
  if (!allowed.includes(res.status)) throw new Error('同步服务返回 ' + res.status + '，本机进度已保留。')
}

export async function testWebDAV(config) {
  const request = connection(config)
  requireStatus(await request('/dav/', 'PROPFIND', {headers:{Depth:'0'}}), [200,207])
  return true
}

export async function syncWebDAV(courseId, config) {
  if (!(await db.manifests.get(courseId))) throw new Error('请先导入需要同步的课程。')
  const request = connection(config)
  const target = folder + 'progress_' + encodeURIComponent(courseId).replaceAll('%3A', ':') + '.json'
  for (let attempt = 0; attempt < 4; attempt++) {
    const current = await request(target, 'GET')
    requireStatus(current,[200,404])
    let progress, condition
    if (current.status === 404) {
      requireStatus(await request(folder, 'MKCOL'), [200,201,204,405])
      progress = await getProgress(courseId)
      condition = {'If-None-Match':'*'}
    } else {
      let remote
      try { remote = await current.json() } catch { throw new Error('云端进度不是有效的 JSON，本机进度已保留。') }
      validateProgress(remote,courseId)
      progress = await mergeIntoCourse(remote,courseId)
      const remoteState = mergeProgress(remote,remote)
      if (JSON.stringify({...progress,device_id:remoteState.device_id}) === JSON.stringify(remoteState)) {
        return {progress,uploaded:false,reason:'up-to-date'}
      }
      const etag = current.headers.get('ETag')
      if (!etag || !strongTag.test(etag)) return {progress,uploaded:false,reason:'read-only'}
      condition = {'If-Match':etag}
    }
    const result = await request(target,'PUT',{
      headers:{'Content-Type':'application/json; charset=utf-8', ...condition},
      body:JSON.stringify(progress),
    })
    if (result.status === 412) continue
    requireStatus(result,[200,201,204])
    return {progress:await getProgress(courseId),uploaded:true,reason:'uploaded'}
  }
  throw new Error('另一台设备仍在写入，请稍后再次同步。本机进度已保留。')
}
