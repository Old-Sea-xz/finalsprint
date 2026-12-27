import {defineConfig} from 'vite'
import {readdir, writeFile} from 'node:fs/promises'
import path from 'node:path'

async function filesIn(dir, prefix = '') {
  const files = []
  for (const entry of await readdir(dir, {withFileTypes: true})) {
    const name = prefix + entry.name
    if (entry.isDirectory()) files.push(...await filesIn(path.join(dir, entry.name), name + '/'))
    else files.push(name)
  }
  return files
}

function offlineApp() {
  let output
  return {
    name: 'finalsprint-offline',
    apply: 'build',
    configResolved(config) { output = path.resolve(config.root, config.build.outDir) },
    transformIndexHtml() {
      return [{tag: 'script', attrs: {src: './register-sw.js', defer: true}, injectTo: 'head'}]
    },
    async closeBundle() {
      const filesOnDisk=await filesIn(output)
      if(filesOnDisk.some(name=>/\.frev(?:-sync)?$/i.test(name))) throw Error('发布目录中不允许包含课程或进度文件')
      await writeFile(path.join(output, 'register-sw.js'), [
        "if ('serviceWorker' in navigator && !window.Capacitor?.isNativePlatform?.()) {",
        "  window.addEventListener('load', () => navigator.serviceWorker.register('./sw.js').catch(() => {}));",
        "}",
      ].join('\n'))
      const entries = (await filesIn(output)).filter(f => !['_headers', 'sw.js', 'release.json', 'runtime-config.json'].includes(f) && !f.startsWith('releases/')).sort()
      const script = [
        "const prefix = 'finalsprint:' + self.registration.scope + ':';",
        "const current = prefix + " + JSON.stringify(String(Date.now())) + ";",
        "const files = " + JSON.stringify(entries) + ".map(f => new URL(f, self.registration.scope).href);",
        "const paths = new Set(files);",
        "self.addEventListener('install', event => event.waitUntil(caches.open(current).then(cache => cache.addAll(files))));",
        "self.addEventListener('activate', event => event.waitUntil((async () => {",
        "  for (const key of await caches.keys()) if (key.startsWith(prefix) && key !== current) await caches.delete(key);",
        "  await self.clients.claim();",
        "})()));",
        "self.addEventListener('fetch', event => {",
        "  const req = event.request;",
        "  if (req.method !== 'GET' || !req.url.startsWith(self.registration.scope)) return;",
        "  const url = new URL(req.url); url.search = ''; url.hash = '';",
        "  if (req.mode === 'navigate' && !paths.has(url.href)) {",
        "    const directory = new URL(url.pathname.replace(/\\/$/, '') + '/index.html', url);",
        "    if (paths.has(directory.href)) url.href = directory.href;",
        "    else url.href = new URL('index.html', self.registration.scope).href;",
        "  }",
        "  const key = url.href;",
        "  if (paths.has(key)) event.respondWith(caches.open(current).then(cache => cache.match(key)).then(hit => hit || fetch(req)));",
        "});",
      ].join('\n')
      await writeFile(path.join(output, 'sw.js'), script)
    },
  }
}

export default defineConfig({
  base: './',
  esbuild: {jsx: 'automatic'},
  worker: {format: 'es'},
  plugins: [offlineApp()],
})
