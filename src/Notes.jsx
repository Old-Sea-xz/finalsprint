import React, {useEffect,useState} from 'react'

// 已保存的文字跟随进度变化，只在输入尚未落盘时保留本地草稿。
export function useNoteDraft(saved) {
  const current = saved?.note ?? ''
  const [draft, edit] = useState()
  useEffect(() => { if (draft === current) edit(undefined) }, [draft, current])
  return [draft ?? current, edit]
}

export function AutoNote({saved, itemId, setPool, ...props}) {
  const [note, edit] = useNoteDraft(saved)
  return <input {...props} maxLength={300} value={note} onChange={e=>edit(e.target.value)}
    onBlur={()=>{ if(note !== (saved?.note ?? '')) setPool(itemId,undefined,note) }}/>
}
