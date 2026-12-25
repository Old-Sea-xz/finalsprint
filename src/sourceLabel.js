const rawImage=/[a-f0-9]{24,}\.(?:jpe?g|png|gif|webp|bmp|pdf)/i
export function caption(value,index){
 return rawImage.test(value)?'试卷原图 '+(index+1):value
}
export function source(q){
 const ref=q.source_ref||''
 if(!rawImage.test(ref))return ref.replace(/^[^·]{1,12}练习 \d+　.*? · /,'')
 const old=q.legacy||{}
 return (old.year?old.year+' 年试卷':'试卷')+(old.question_number?' 第 '+old.question_number+' 题':'')+
   (q.answer==null?'（缺参考答案）':ref.includes('推算')?'（推算答案，供参考）':'')
}
