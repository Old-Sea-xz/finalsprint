import {Capacitor, registerPlugin} from '@capacitor/core'

const files = registerPlugin('SprintFiles')
export const isAndroid = () => Capacitor.isNativePlatform() && Capacitor.getPlatform() === 'android'

// Capacitor（MIT）提供 WebView 的本机文件 URL。课程包始终以 Blob 交给导入器。
export async function listenIncoming(onFile, onError) {
  if (!isAndroid()) return () => {}
  let stopped = false, running = false, requested = false
  async function drain() {
    requested = true
    if (running || stopped) return
    running = true
    const tried = new Set()
    try {
      while (requested && !stopped) {
        requested = false
        const {files: items} = await files.pending()
        for (const item of items) {
          if (stopped) break
          if (tried.has(item.id)) continue
          tried.add(item.id)
          try {
            const path = item.path.split('/').map(encodeURIComponent).join('/')
            const response = await fetch(Capacitor.convertFileSrc(path))
            if (!response.ok) throw new Error('无法读取待导入的文件。')
            const blob = await response.blob()
            if (stopped) break
            const accepted = await onFile(new File([blob], item.name, {type:blob.type}))
            // 仅清理已导入或确认损坏的收件副本，临时失败留待重试。原文件始终由发送方保留。
            if (accepted === true || accepted === 'invalid-zip') await files.acknowledge({id:item.id})
          } catch (error) { if (!stopped) onError?.(error) }
        }
      }
    } catch (error) { if (!stopped) onError?.(error) }
    finally { running = false }
  }
  const incoming = await files.addListener('incoming', drain)
  const errors = await files.addListener('fileError', event => onError?.(new Error(event.message)))
  const resume = () => { if (document.visibilityState === 'visible') drain() }
  document.addEventListener('visibilitychange', resume)
  drain()
  return () => {
    stopped = true
    document.removeEventListener('visibilitychange', resume)
    incoming.remove()
    errors.remove()
  }
}

export async function shareProgress(file) {
  if (isAndroid()) {
    await files.share({name:file.name, text:await file.text()})
  } else {
    const href = URL.createObjectURL(file)
    const link = document.createElement('a')
    link.href = href
    link.download = file.name
    document.body.append(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(href), 60000)
  }
  return true
}

export const printExam = () => isAndroid() ? files.printExam() : window.print()
