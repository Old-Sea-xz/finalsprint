import {mkdir,readFile,writeFile,readdir} from 'node:fs/promises'
import {extname} from 'node:path'
const base='dist/assets/',files=await readdir(base)
const pick=(prefix,suffix)=>files.find(f=>f.startsWith(prefix)&&f.endsWith(suffix))
const data=async path=>(await readFile(path)).toString('base64')
const worker=pick('course-import-','.js')
let js=await readFile(base+pick('index-','.js'),'utf8')
const token='new URL("'+worker+'",import.meta.url).href'
if(!js.includes(token))throw Error('Worker URL changed')
const constructor='new Worker(new URL(""+'+token+',import.meta.url),{type:"module"})'
if(!js.includes(constructor))throw Error('Unexpected worker constructor')
js=js.replace(constructor,'new Worker(offlineWorker)')
let css=await readFile(base+pick('index-','.css'),'utf8')
for(const f of files.filter(f=>/\.(woff2?|ttf)$/.test(f))){
 const type=extname(f).slice(1)
 css=css.replaceAll('./'+f,'data:font/'+type+';base64,'+await data(base+f))
}
if(css.includes('url(./'))throw Error('External CSS asset')
const inline='const offlineWorker=URL.createObjectURL(new Blob([Uint8Array.from(atob("'+await data(base+worker)+'"),x=>x.charCodeAt(0))],{type:"text/javascript"}));\n'+
 'window.finalSprintDemo="data:application/zip;base64,'+await data('dist/demo.frev')+'";\n'
const html='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="data:image/png;base64,'+await data('dist/icon-192.png')+'"><title>FinalSprint · 期末冲刺</title><style>'+css+'</style><body><div id="root"></div><script type="module">'+inline+js.replaceAll(/<\/script/gi,'<\\/script')+'</script></body></html>'
await mkdir('release',{recursive:true})
await writeFile('release/FinalSprint.html',html)
console.log('Offline HTML:',Buffer.byteLength(html))
