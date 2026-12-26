"""可复算的离散算法过程。输入仅为作者给出的数字和显式方法名。"""
from collections import deque
from fractions import Fraction
import re
import sys

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def need(test, why="数值或项数超出支持范围"):
    if not test:
        raise ValueError(why)


def number(s):
    need(re.fullmatch("[0-9]{1,8}",s),"仅支持非负整数")
    return int(s)


def vector(s):
    return [number(x) for x in s.split(",")]


def mean(a):
    result = sum(a,Fraction())/len(a)
    return str(result) if result.denominator==1 else f"{result}≈{float(result):.4f}"


def schedule(method,args):
    """单核无切换开销。任务以输入次序标识，SRT 平局不抢占。"""
    quantum=number(args[0]) if method in ("RR","RRold") else None
    if quantum is not None:
        need(quantum>0,"时间片为正整数")
        args=args[1:]
    need(1<=len(args)<=len(LETTERS))
    arrival,service=zip(*[(number(a),number(s)) for a,s in (item.split("/") for item in args)])
    need(min(service)>0,"服务时间必须大于零")
    if quantum:
        need(sum((s+quantum-1)//quantum for s in service)<=120,"时间片段过多")
    pending=deque(sorted(range(len(args)),key=lambda i:arrival[i]))
    left=list(service)
    ready=[]
    t=0
    running=None
    start,finish={},{}
    trace,decisions=[],[]

    def admit(inclusive=True):
        while pending and (arrival[pending[0]]<t or (inclusive and arrival[pending[0]]==t)):
            ready.append(pending.popleft())

    while pending or ready:
        if not ready and t<arrival[pending[0]]:
            trace.append((t,arrival[pending[0]],"空闲"))
            t=arrival[pending[0]]
        admit()
        if method=="SJF":
            job=min(ready,key=lambda i:(service[i],arrival[i],i))
        elif method=="SRT":
            job=min(ready,key=lambda i:(left[i],i!=running,arrival[i],i))
            decisions.append(f"t={t} 剩余 "+", ".join(LETTERS[i]+"="+str(left[i]) for i in ready))
        elif method=="HRRN":
            r={i:1+Fraction(t-arrival[i],service[i]) for i in ready}
            job=min(ready,key=lambda i:(-r[i],arrival[i],i))
            decisions.append(f"t={t} 响应比 "+", ".join(f"{LETTERS[i]}={v}" for i,v in r.items()))
        else:
            job=ready[0]
        ready.remove(job)
        start.setdefault(job,t)
        run=left[job]
        if quantum:
            run=min(run,quantum)
        if method=="SRT" and pending:
            run=min(run,arrival[pending[0]]-t)
        trace.append((t,t+run,LETTERS[job]))
        t+=run
        left[job]-=run
        admit(method!="RRold")
        running=None
        if left[job]:
            running=job
            ready.append(job)
        else:
            finish[job]=t
        if method=="RRold":
            admit()
    turn=[finish[i]-a for i,a in enumerate(arrival)]
    weighted=[Fraction(v,s) for v,s in zip(turn,service)]
    rule={"RR":"片长"+str(quantum)+"，边界新到先于旧任务回队",
          "RRold":"片长"+str(quantum)+"，片内到达先入队，边界先回队再接纳同时新到",
          "HRRN":"响应比最高者先运行",
          "SRT":"剩余最短，同长不抢占","FCFS":"先到先服务","SJF":"非抢占，服务最短者先运行"}[method]
    rows=[("RR" if quantum else method)+"，"+rule+"；其他平局按到达、输入顺序。",*decisions,
          " → ".join(f"{name}[{a},{b})" for a,b,name in trace),
          "进程　到达 / 服务 / 首次开始 / 完成 / 周转 / 等待 / 首次响应时长 / 带权周转"]
    for i,v in enumerate(turn):
        rows.append(f"{LETTERS[i]}　{arrival[i]} / {service[i]} / {start[i]} / {finish[i]} / {v} / {v-service[i]} / {start[i]-arrival[i]} / {weighted[i]}")
    rows.append(f"平均周转={mean(turn)}，平均带权周转={mean(weighted)}。")
    return "\n".join(rows)


def replace_pages(method,args):
    n=number(args[0])
    need(1<=n<=16 and 2<=len(args)<=81)
    seq=list(map(number,args[1:]))
    frames=[None]*n
    stamp=[-1]*n
    use=[0]*n
    pointer=faults=0
    clock=method=="CLOCK"
    rule={"FIFO":"命中不改装入序","LRU":"每次访问更新最近时刻",
          "OPT":"淘汰下次访问最远页，平局取小框号","CLOCK":"指针从框0开始，装入、命中置1，命中不移针，换入后指向下一框"}[method]
    rows=[method+f"，初始{n}个空框；"+rule+"。"]
    for k,page in enumerate(seq):
        detail=""
        hit=page in frames
        if hit:
            i=frames.index(page)
            action="命中"
        else:
            faults+=1
            if clock:
                cleared=[]
                while use[pointer]:
                    cleared.append(str(pointer))
                    use[pointer]=0
                    pointer=(pointer+1)%n
                i=pointer
                pointer=(pointer+1)%n
                if cleared:
                    detail="，清零框"+"→".join(cleared)+f" 后选框{i}"
            elif None in frames:
                i=frames.index(None)
            elif method=="OPT":
                future=seq[k+1:]
                next_at=[k+2+future.index(v) if v in future else None for v in frames]
                i=max(range(n),key=lambda j:next_at[j] or len(seq)+1)
                detail="，换前各页下次访问序号 "+" ".join(f"{v}→{p or '无'}" for v,p in zip(frames,next_at))
            else:
                i=stamp.index(min(stamp))
            action="装入" if frames[i] is None else f"淘汰{frames[i]}"
            frames[i]=page
        if not hit or method=="LRU":
            stamp[i]=k
        use[i]=1
        state=" ".join("–" if x is None else str(x) for x in frames)
        extra="，使用位"+"".join(map(str,use))+f"，指针{pointer}" if clock else ""
        if method in ("FIFO","LRU"):
            occupied=[j for j,p in enumerate(frames) if p is not None]
            by_time=sorted(occupied,key=lambda j:stamp[j],reverse=method=="LRU")
            extra=("，队首至队尾 " if method=="FIFO" else "，新至旧 ")+ "→".join(str(frames[j]) for j in by_time)
        rows.append(f"{k+1}. 访{page} {action} → [{state}]{extra}{detail}")
    return "\n".join(rows+[f"缺页{faults}次，命中{len(seq)-faults}次，缺页率{faults}/{len(seq)}。"])


def memory(method,args):
    holes,requests=map(vector,args)
    need(0<min(holes+requests) and len(holes)<=24 and len(requests)<=32)
    rows=[method+"，空闲区按地址升序编号，从低端切割；余量均保留，平局取低址。"]
    for r in requests:
        ok=[i for i,h in enumerate(holes) if h>=r]
        if ok:
            j=min(ok,key=lambda i:{"FF":i,"BF":holes[i],"WF":-holes[i]}[method])
            holes[j]-=r
            result=f"分到第{j+1}区"
        else:
            result="无连续空间，失败"
        rows.append(f"请求{r}，{result}，各原区剩余{holes}。")
    return "\n".join(rows)


def disk(method,args):
    end,head=map(number,args[:2])
    sequence=list(map(number,args[2:]))
    need(1<=len(sequence)<=80 and max([head]+sequence)<=end)
    rule="磁道0至"+str(end)+"，"
    if method=="SSTF":
        path=[head]
        while sequence:
            x=min(sequence,key=lambda y:(abs(path[-1]-y),y))
            path.append(x)
            sequence.remove(x)
        rule+="每次选最近请求，等距取小磁道号"
    elif method=="DISK":
        path=[head]+sequence
        rule+="按输入顺序服务"
    else:
        inc=method.endswith("+")
        a=sorted((x for x in sequence if (x>=head if inc else x<=head)),reverse=not inc)
        b=sorted((x for x in sequence if (x<head if inc else x>head)),reverse=inc)
        path=[head]+a
        circular=method.startswith("C")
        edge=end if inc else 0
        rule+=method+"，先向"+("大" if inc else "小")+"号移动，完成末次请求即停"
        if b:
            if "SCAN" in method and path[-1]!=edge:
                path.append(edge)
            if circular:
                if "SCAN" in method and b[-1]!=end-edge:
                    path.append(end-edge)
                b.reverse()
            path.extend(b)
        if circular:
            rule+="，回跳计距离"
    jumps=[abs(a-b) for a,b in zip(path,path[1:])]
    return rule+"。\n"+"→".join(map(str,path))+"\n总移动量="+"+".join(map(str,jumps))+f"={sum(jumps)} 磁道。"


def banker(args,request=None):
    avail=vector(args[0])
    need(1<=len(avail)<=12 and 1<=len(args)-1<=26)
    alloc,limit=zip(*[(vector(a),vector(m)) for a,m in (entry.split("/") for entry in args[1:])])
    need(all(len(x)==len(avail) for x in alloc+limit),"资源维数不一")
    total=[v+sum(col) for v,col in zip(avail,zip(*alloc))]
    need(all(a<=m<=t for row,cap in zip(alloc,limit) for a,m,t in zip(row,cap,total)),"持有量≤最大需求≤系统总量")
    remaining=[[m-a for a,m in zip(row,cap)] for row,cap in zip(alloc,limit)]
    rows=[f"资源总量{total}，Available={avail}。各向量逐分量比较。",
          "进程　已分配 / 最大需求 / 尚需（最大需求−已分配）"]
    for i,(a,m,r) in enumerate(zip(alloc,limit,remaining)):
        rows.append(f"{LETTERS[i]}　{a} / {m} / {r}")
    if request is not None:
        name,values=request.split("/")
        need(len(name)==1 and name in LETTERS[:len(alloc)],"无此请求进程")
        k=LETTERS.index(name)
        req=vector(values)
        need(len(req)==len(avail),"请求维数不一")
        rows.append(f"{name} 请求 {req}。")
        if any(v>n for v,n in zip(req,remaining[k])):
            return "\n".join(rows+["请求超过声明的尚需量，报错，不分配。"])
        if any(v>w for v,w in zip(req,avail)):
            return "\n".join(rows+["请求不超过尚需量，超过当前可用量，等待。"])
        avail=[w-v for w,v in zip(avail,req)]
        alloc[k][:]=[a+v for a,v in zip(alloc[k],req)]
        remaining[k]=[n-v for n,v in zip(remaining[k],req)]
        rows.append(f"请求未超过 Need 和 Available。试分配后 Available={avail}，"
                    f"{name} 的 Allocation={alloc[k]}，Need={remaining[k]}。")
    jobs=list(range(len(alloc)))
    work=avail.copy()
    safe=[]
    rows.append(f"Work={work}，每轮从 A 起按输入顺序寻找尚未完成且可满足的进程。")
    while jobs:
        job=next((i for i in jobs if all(a<=w for a,w in zip(remaining[i],work))),None)
        if job is None:
            return "\n".join(rows+["剩余进程均有至少一维需求超出Work，状态不安全。"+
                                      ("撤销试分配，保留原状态，请求等待。" if request else "")])
        jobs.remove(job)
        safe.append(LETTERS[job])
        updated=[a+w for a,w in zip(alloc[job],work)]
        rows.append(f"{LETTERS[job]} 满足Need≤Work，Work={work}+{alloc[job]}={updated}。")
        work=updated
    return "\n".join(rows+["安全序列："+"→".join(safe)+"。"+("可批准请求。" if request else "")])


def solve(spec):
    need(0<len(spec.strip())<=1500,"算式长度无效")
    method,*args=spec.split()
    need(args,"缺输入")
    if method in ("SJF","FCFS","HRRN","SRT","RR","RRold"):
        return schedule(method,args)
    if method in ("FIFO","LRU","OPT","CLOCK"):
        return replace_pages(method,args)
    if method in ("FF","BF","WF"):
        return memory(method,args)
    if method in ("DISK","SSTF") or re.fullmatch(r"C?(SCAN|LOOK)[+-]",method):
        return disk(method,args)
    if method=="BANK":
        return banker(args)
    if method=="REQUEST":
        need(len(args)>=3)
        return banker(args[1:],args[0])
    raise ValueError("不支持的算法 "+method)


def expand(text):
    result=re.sub(r"@\[([^\[\]\n]+)\]",lambda m:solve(m[1]),text)
    need("@[" not in result,"未闭合的运算指令")
    return result


if __name__=="__main__":
    try:
        for item in sys.argv[1:]:
            print(solve(item))
    except ValueError as exc:
        sys.exit(str(exc))
