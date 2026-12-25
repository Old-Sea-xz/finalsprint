const upstream = 'https://dav.jianguoyun.com'
const folder = '/dav/FinalSprint/'
const filename = /^\/dav\/FinalSprint\/progress_[A-Za-z0-9_][A-Za-z0-9._:-]*\.json$/
const methods = ['OPTIONS','PROPFIND','MKCOL','GET','PUT','HEAD']
const strongTag = /^"[\x21\x23-\x7e\x80-\xff]*"$/
const cors = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': methods.join(', '),
  'Access-Control-Allow-Headers': 'Authorization, Content-Type, Depth, If-Match, If-None-Match',
  'Access-Control-Expose-Headers': 'ETag, DAV, Allow, Last-Modified',
  'Cache-Control': 'no-store',
}

export default {
  async fetch(request) {
    const url = new URL(request.url)
    const method = request.method
    const reply = (status, text = null) => new Response(text, {status,headers:cors})
    // 仅接受固定的资料夹和进度文件。目标主机不由请求参数指定。
    if (url.search || !(['/dav/',folder].includes(url.pathname) || filename.test(url.pathname))) return reply(403)
    if (!methods.includes(method)) return reply(405)
    if (method === 'OPTIONS') return reply(204)
    if (url.pathname === '/dav/' && method !== 'PROPFIND') return reply(403)
    if (method === 'MKCOL' && url.pathname !== folder) return reply(403)
    if (method === 'PUT' && !filename.test(url.pathname)) return reply(403)
    const headers = new Headers()
    const auth = request.headers.get('Authorization')
    if (!auth || !/^Basic \S+$/i.test(auth)) return reply(401)
    headers.set('Authorization',auth)
    if (method === 'PROPFIND') {
      if (url.pathname === '/dav/' && ![null, '0'].includes(request.headers.get('Depth'))) return reply(403)
      headers.set('Depth',url.pathname === folder && request.headers.get('Depth') === '1' ? '1' : '0')
    }
    if (method === 'PUT') {
      const match = request.headers.get('If-Match'), none = request.headers.get('If-None-Match')
      if (match !== null && none === null && strongTag.test(match)) headers.set('If-Match',match)
      else if (none === '*' && match === null) headers.set('If-None-Match','*')
      else return reply(428)
    }
    const contentType = request.headers.get('Content-Type')
    if (contentType) headers.set('Content-Type',contentType)
    try {
      const response = await fetch(upstream + url.pathname, {
        method, headers, redirect:'manual', cache:'no-store',
        body:['PUT','PROPFIND','MKCOL'].includes(method) ? request.body : undefined,
      })
      if (response.status >= 300 && response.status < 400) return reply(502)
      const out = new Headers(cors)
      for (const key of ['Content-Type','ETag','DAV','Allow','Last-Modified']) {
        if (response.headers.has(key)) out.set(key,response.headers.get(key))
      }
      return new Response(method === 'HEAD' || response.status === 204 ? null : response.body,
        {status:response.status,headers:out})
    } catch { return reply(502) }
  },
}
