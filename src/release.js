// 与 Android 的 versionCode 一致。发布时通过 Pages 的 release.json 提供下载地址。
export const versionCode = 13

export function newerRelease(data, localVersion=versionCode) {
  if (!Number.isSafeInteger(data?.versionCode) || data.versionCode <= localVersion) return null
  try {
    const url = new URL(data.downloadUrl)
    if (url.protocol !== 'https:' || url.username || url.password) return null
    return {versionCode:data.versionCode, versionName:String(data.versionName||data.versionCode),
      notes:typeof data.notes==='string'?data.notes:'', downloadUrl:url.href}
  } catch { return null }
}

export async function checkAppUpdate() {
  if (!window.Capacitor?.isNativePlatform?.() || !navigator.onLine) return null
  try {
    const config = await fetch('./runtime-config.json', {cache:'no-store'}).then(r=>r.json())
    if (!config.releaseUrl) return null
    const uri=new URL(config.releaseUrl)
    if(uri.protocol!=='https:') return null
    const response=await fetch(uri.href,{cache:'no-store',credentials:'omit',redirect:'error'})
    return response.ok?newerRelease(await response.json()):null
  } catch { return null }
}
