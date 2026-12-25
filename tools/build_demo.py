"""重建播放器自带的原创进程调度章节。"""
from pathlib import Path
import os
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "finalsprint" / "scripts"))
from validate_and_pack import pack_course


INK, GRAY, LINE, PAPER, ORANGE = "#222522", "#555b55", "#c9c7bc", "#f5f3eb", "#b64c2c"
COLORS = {"A": "#313933", "B": "#737c70", "C": ORANGE}
SOURCE = "FinalSprint 原创讲义 · 进程调度"


def font(size, bold=False):
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates = [fonts / ("msyhbd.ttc" if bold else "msyh.ttc"),
                  Path("/usr/share/fonts/opentype/noto") / ("NotoSansCJK-Bold.ttc" if bold else "NotoSansCJK-Regular.ttc"),
                  Path("/System/Library/Fonts/PingFang.ttc")]
    for file in candidates:
        if file.is_file():
            return ImageFont.truetype(str(file), size)
    raise SystemExit("生成插图需要微软雅黑、思源黑体或苹方。")


def draw_figures(assets):
    def sheet(height):
        img = Image.new("RGB", (1740, height), PAPER)
        return img, ImageDraw.Draw(img)

    def label(draw, x, y, text, size, fill=INK, bold=False, anchor="lm"):
        draw.text((x, y), text, font=font(size, bold), fill=fill, anchor=anchor)

    img, d = sheet(646)
    label(d, 76, 70, "同一批进程，两种调度顺序", 52, bold=True)
    label(d, 78, 145, "到达 / 服务时间　　A  0 / 5　　 B  1 / 3　　 C  2 / 1", 32, GRAY)
    left, unit = 270, 150
    for title, y, runs in [("FCFS", 258, [("A", 0, 5), ("B", 5, 8), ("C", 8, 9)]),
                           ("SJF", 396, [("A", 0, 5), ("C", 5, 6), ("B", 6, 9)])]:
        label(d, 78, y+42, title, 38, bold=True)
        for name, start, end in runs:
            x, after = left + unit*start, left + unit*end
            d.rounded_rectangle((x, y, after-4, y+85), radius=9, fill=COLORS[name])
            label(d, (x+after)/2, y+41, name, 44, "#ffffff", True, "mm")
        for time in sorted({x for _,s,e in runs for x in (s,e)}):
            x = left + unit*time
            d.line((x, y+89, x, y+99), fill=GRAY, width=2)
            label(d, x, y+118, str(time), 28, GRAY, anchor="mm")
    d.line((78, 555, 1640, 555), fill=LINE, width=2)
    label(d, 78, 599, "时刻 5：B、C 都已到达。FCFS 选先到的 B，非抢占 SJF 选服务时间更短的 C。", 31)
    img.save(assets / "schedule.png", optimize=True)

    img, d = sheet(628)
    label(d, 76, 70, "从进程 B 的视角读时间", 52, bold=True)
    label(d, 76, 146, "非抢占 SJF　｜　A 先运行，C 接着用 1 个时间单位，最后才轮到 B。", 32, GRAY)
    left, unit, y = 150, 165, 285
    points = [(0, 1, "尚未到达", "#e3e1d6", INK), (1, 6, "就绪队列等待", "#ddd3be", INK), (6, 9, "占用 CPU", COLORS["B"], "#ffffff")]
    for s,e,title,color,ink in points:
        x, after = left + unit*s, left + unit*e
        d.rounded_rectangle((x,y,after-4,y+80),8,fill=color)
        label(d,(x+after)/2,y+40,title,27,ink,True,"mm")
    for t, text in [(1,"到达 1"),(6,"开始 6"),(9,"完成 9")]:
        x=left+unit*t
        d.line((x,y-25,x,y-2),fill=GRAY,width=3)
        label(d,x,y-55,text,32,INK,True,"mm")
    x, end=left+unit, left+unit*9
    d.line((x,y+112,x,y+142,end,y+142,end,y+112),fill=ORANGE,width=5)
    label(d,(x+end)/2,y+190,"周转时间 = 9 − 1 = 8",42,ORANGE,True,"mm")
    label(d,76,567,"等待时间 = 6 − 1 = 5　　　服务时间 = 9 − 6 = 3　　　周转时间 = 5 + 3",32)
    img.save(assets / "turnaround.png",optimize=True)

    img,d = sheet(576)
    label(d,76,70,"新进程到达，是否必须换人？",50,bold=True)
    label(d,76,145,"A 已运行 1 个时间单位，剩余 4。此时 B 到达，服务时间为 3。",32,GRAY)
    entries=[(74,"非抢占 SJF","A 继续运行","到下一次调度点，再在就绪队列中选最短作业。"),
             (876,"最短剩余时间优先","B 立即接手","B 的 3 小于 A 的剩余 4，此时重新分派 CPU。")]
    for x,title,choice,reason in entries:
        d.rounded_rectangle((x,221,x+785,491),16,fill="#fffdf6",outline=LINE,width=2)
        label(d,x+32,269,title,34,GRAY)
        label(d,x+32,348,choice,48,ORANGE,True)
        label(d,x+32,432,reason,25,INK)
    img.save(assets/"preemption.png",optimize=True)


def build(assets):
    def fig(name, caption):
        return {"path": "assets/" + name + ".png", "caption": caption}

    gantt = fig("schedule", "图 1　两种算法下 A 都先运行至时刻 5。此时 B、C 都在就绪队列中，调度规则决定谁先用 CPU。")
    times = fig("turnaround", "图 2　进程 B 从时刻 1 到时刻 9 一共历时 8，其中等待 5、运行 3。")
    preempt = fig("preemption", "图 3　在时刻 1 比较非抢占 SJF 与最短剩余时间优先。后者比较剩余量，会切换到 B。")
    def node(key,parent,order,title,priority,hint=None):
        return {"id":key,"parent_id":parent,"order":order,"title":title,"priority":priority,
                "teacher_quotes":[{"quote":hint,"source":"原创示例讲义","page":1}] if hint else []}
    def card(key,node,term,definition,points=(),pictures=()):
        return {"id":key,"node_id":node,"track":"memory","term":term,"definition":definition,
                "key_points":list(points),"images":list(pictures),"source_ref":SOURCE}
    def step(n,label,rule,trap):
        return {"step_no":n,"label":label,"formula_or_rule":rule,"trap_note":trap}
    def quiz(key,node,kind,stem,answer,explanation,options=None,template=None,pics=()):
        item={"id":key,"node_id":node,"track":"compute" if template else "memory","q_type":kind,
              "stem":stem,"answer":answer,"explanation":explanation,"images":list(pics),"source_ref":SOURCE}
        if options:
            item["options"]=options
        if template:
            item["linked_template_id"]=template
        return item
    course={"outline_nodes":[
        node("dispatch",None,1,"调度时间线","high","先圈出已经到达的进程，再按题目指定的规则选择。"),
        node("ready","dispatch",1,"就绪队列","mid"),
        node("preempt","dispatch",2,"抢占与非抢占","high"),
        node("metrics",None,2,"时间指标","high"),
        node("weighted","metrics",1,"带权周转时间","mid"),
        node("tradeoffs",None,3,"调度取舍","low"),
        node("starve","tradeoffs",1,"长作业饥饿","mid"),
    ],"concept_cards":[
        card("reading-gantt","dispatch","读懂进程甘特图","横轴表示时间，每段色块表示该时段占用 CPU 的进程。同一组进程换一种调度规则，完成顺序就可能改变。",
             ["本例假设单核、无 I/O 阻塞、进程切换耗时为零。"],[gantt]),
        card("dispatch-point","dispatch","调度点","处理机可以重新选择运行进程的时刻称为调度点。非抢占算法在当前进程结束或主动阻塞时才重新分派。"),
        card("ready-meaning","ready","就绪队列","已经到达、具备运行条件、正在等待 CPU 的进程进入就绪队列。正在运行、尚未到达和正在等待 I/O 的进程都不在其中。"),
        card("idle-gap","ready","空闲区间","当没有正在运行的进程且就绪队列为空时，CPU 才空闲，直到有进程到达或恢复就绪。甘特图应保留这段空白，后续区间按真实时间标注。"),
        card("preempt-rule","preempt","抢占的判断","抢占算法允许系统暂停正在运行的进程，把 CPU 分给另一个就绪进程。允许抢占时，还要检查新进程是否满足切换条件。",pictures=[preempt]),
        card("metric-turnaround","metrics","周转时间","周转时间等于完成时刻减去到达时刻。一次 CPU 执行、无阻塞的题目中，周转时间等于就绪等待时间加服务时间。",
             [r"$T_i=C_i-A_i$。先逐个进程计算，再求算术平均。"],[times]),
        card("metric-response","metrics","响应时间","首次得到 CPU 的时刻减去到达时刻，就是首次响应时间。进程运行过程有多次暂停时，后续等待不计入首次响应。"),
        card("metric-weighted","weighted","带权周转时间","用一个进程的周转时间除以它的服务时间，可以衡量相对于自身运行需求所付出的等待代价。",
             [r"$W_i=T_i/S_i$。先分别计算每个进程的比值，再对这些比值取平均。"]),
        card("convoy","tradeoffs","护航效应","一个先到的长作业占住 CPU，后续许多短作业只能排队等待。先来先服务不区分服务时间，容易出现这种情况。"),
        card("starvation","starve","饥饿","进程一直就绪，却因其他任务持续获得更高调度优先级而长期无法执行。短作业不断到来时，等待的长作业可能一直被跳过。"),
    ],"contrast_matrices":[
        {"id":"compare-rules","node_id":"dispatch","track":"memory","title":"FCFS 与非抢占 SJF",
         "dimensions":[{"heading":"同一调度点怎样选人","items":[{"name":"FCFS","diff_point":"比较到达时间，选择等待队列中最先到达的进程。"},
                                                               {"name":"非抢占 SJF","diff_point":"只在已经就绪的候选中比较服务时间，优先选最短的。"}]}],
         "summary":"先确定候选，再比较到达先后或服务时间。","source_ref":SOURCE},
        {"id":"compare-times","node_id":"metrics","track":"memory","title":"等待、响应与周转",
         "dimensions":[{"heading":"分别记录哪一段","items":[{"name":"等待","diff_point":"把进程处于就绪态的各段时间相加。"},
             {"name":"首次响应","diff_point":"从首次到达到第一次运行。"},{"name":"周转","diff_point":"从首次到达到最终完成。"}]}],
         "summary":"发生抢占时，多段等待仍要累加，首次响应时间只算一次。","source_ref":SOURCE}],
        "derivation_chains":[
            {"id":"template-sjf","node_id":"dispatch","track":"compute","title":"非抢占 SJF 排程",
             "trigger_signals":["给定到达时间与服务时间","要求画出非抢占短作业优先的执行顺序"],
             "steps":[step(1,"标出到达时刻","按到达时间列出所有进程，以第一个到达点启动时间轴。","不要把尚未到达的短进程提前放入队列。"),
                      step(2,"筛选并运行","只在当前就绪进程中选服务时间最短者，让它运行至结束。","中途有新进程到达，也要等当前进程结束。"),
                      step(3,"更新就绪队列","记下完成时刻，纳入期间新到达的进程，重复选择直到完成。","队列为空时直接跳到下一个到达时刻。")],
             "worked_example_ref":"q-sjf","source_ref":SOURCE},
            {"id":"template-turnaround","node_id":"metrics","track":"compute","title":"平均周转时间",
             "trigger_signals":["有执行时间轴或完成时刻表","求各进程周转时间与平均值"],
             "steps":[step(1,"读出完成时刻","读出每个进程在时间轴上最后一段的右端点。","抢占的进程可能在同一图中出现多次。"),
                      step(2,"逐个减到达时刻",r"$T_i=C_i-A_i$。为每个进程分别计算周转时间。","到达时间不一定都为零。"),
                      step(3,"汇总平均",r"$\overline{T}=(T_1+\cdots+T_n)/n$。","分母使用进程数。")],
             "worked_example_ref":"q-average","source_ref":SOURCE}],
        "quiz_items":[
            quiz("q-sjf","dispatch","mcq_single","A、B、C 的到达时刻分别为 0、1、2，服务时间分别为 5、3、1。非抢占 SJF 下，B 在哪个时刻开始运行？","C",
                 "0 时刻只有 A 就绪。5 时刻 A 完成，C 用 1 个时间单位，B 从时刻 6 开始。",["A. 1","B. 5","C. 6","D. 8"],"template-sjf"),
            quiz("q-ready","ready","mcq_multi","哪些进程属于时刻 4 的就绪队列？",["B","D"],"就绪进程已经到达且不受 I/O 等事件阻塞，正在等待处理机。",
                 ["A. 正占用 CPU 的 A","B. 已到达、等待 CPU 的 B","C. 等待读盘完成的 C","D. 时间片用尽、回到就绪队列的 D"]),
            quiz("q-gap","ready","cloze","A 在时刻 3 结束，下一进程 B 到时刻 5 才到达，期间没有其他进程就绪。图中 3～5 应标为____。","CPU 空闲","此时没有可调度的进程，横轴仍应向前走。"),
            quiz("q-compare","preempt","short_answer","A 正运行时，服务时间更短的 B 到达。解释非抢占 SJF 与最短剩余时间优先分别会怎样处理。",
                 "非抢占 SJF 让 A 继续运行。最短剩余时间优先比较 B 的服务时间和 A 的剩余时间，B 更短时才会抢占。",
                 "抢占时比较剩余量。即使 B 的总服务时间比 A 原来的服务时间短，也可能超过 A 的剩余时间。"),
            quiz("q-average","metrics","calculation","A、B、C 分别在 0、1、2 到达。执行时间轴依次为 A（0～5）、C（5～6）、B（6～9）。求平均周转时间。",
                 r"$17/3\approx5.67$ 个时间单位。","A、B、C 的周转时间依次为 5−0、9−1、6−2，合计 17，除以 3。",template="template-turnaround"),
            quiz("q-response","metrics","mcq_single","某进程已首次运行，随后又被抢占。后续的这段就绪等待会增加哪项累计指标？","B","后续等待会增加总等待时间。首次响应的终点已经确定。",
                 ["A. 首次响应时间","B. 总等待时间","C. 已执行的 CPU 服务时间"]),
            quiz("q-starvation","starve","short_answer","为什么持续到达的短作业可能让某个长作业长期得不到 CPU？",
                 "每次分派时都有比它服务时间更短的就绪作业，长作业一直排在后面。","饥饿发生时系统整体仍在推进，却有个别进程长期等待。"),
        ]}
    prompts=['甘特图中的横轴和色块分别表示什么？','调度点是什么？非抢占算法何时重新分派？','哪些进程属于就绪队列？','CPU 的空闲区间如何判定？','什么情况下发生抢占？','如何计算周转时间？','响应时间的起点与终点是什么？','带权周转时间如何计算？','什么是护航效应？','什么是进程饥饿？']
    for card, prompt in zip(course['concept_cards'],prompts,strict=True):
        card['prompt']=prompt
        card['recall']=[card['definition']]
    paper = [
        quiz("mock-a1","ready","mcq_single","单处理机系统中，甲正在运行，乙的磁盘读操作刚完成。乙已具备运行条件，但调度器尚未切换。此时乙处于哪种状态？","B","I/O 已完成，阻塞条件解除。乙尚未获得处理机，处于就绪态。选对得 3 分。",
             ["运行态","就绪态","阻塞态","终止态"]),
        quiz("mock-a2","metrics","mcq_single","某进程在首次获得 CPU 后又经历了一段 I/O 等待。若只缩短这段等待，其他各阶段耗时不变，哪项指标一定不变？","C","首次响应时间在首次获得 CPU 时已确定。等待缩短会使完成时刻提前，周转时间及带权周转时间也会减小。选对得 3 分。",
             ["完成时刻","周转时间","首次响应时间","带权周转时间"]),
        quiz("mock-a3","starve","short_answer","有人认为，非抢占短作业优先调度只要让 CPU 持续忙碌，就能保证每个就绪作业最终运行。判断该说法，并构造一个反例。",
             "不成立。CPU 持续忙碌只能说明有作业在执行，不能保证每个作业都获得处理机。",
             "判断并区分系统忙碌与个体等待（2 分）。忽略切换开销，设需 10 ms 的长作业在时刻 0 已就绪。从时刻 0 开始，每隔 1 ms 到达一个只需 1 ms 的短作业，同刻到达参与调度（2 分）。每次分派都优先选择短作业，长作业无限期等待，发生饥饿（2 分）。"),
        quiz("mock-a4","dispatch","calculation","单处理机采用非抢占短作业优先调度，忽略切换开销，无 I/O。同一时刻到达的作业参与当次调度。甲、乙、丙分别在 0、1、3 ms 到达，服务时间分别为 4、6、2 ms。丁在整数时刻 t（t > 4，单位为 ms）到达，需运行 1 ms。若乙在 6 ms 开始运行，求 t 的最小值，列出此时的执行时间轴并求平均周转时间。",
             "t 的最小值为 7 ms，平均周转时间为 6 ms。",
             "甲先运行 0～4，丙比乙短，运行 4～6（2 分）。若 t ≤ 6，丁将优先于乙运行，故最小整数 t 为 7（2 分）。乙在 6～12 运行，丁不能抢占，在 12～13 运行（2 分）。甲、乙、丙、丁的周转时间依次为 4、11、3、6 ms（1 分）。平均值为 (4 + 11 + 3 + 6) / 4 = 6 ms（1 分）。",template="template-sjf")]
    rows=[]
    for i,(item,section,score,change) in enumerate(zip(paper,["一、单项选择题"]*2+["二、简答题","三、计算题"],[3,3,6,8],
        ["在 I/O 完成与分派之间判断进程状态","通过缩短等待辨认不变指标","用反例区分系统利用率与个体公平","根据已知开始时间反推最早到达界限"]),1):
        item['source_ref']=f"模拟卷 A · 第 {i} 题"
        rows.append(dict(quiz_id=item["id"],section=section,points=score,variation=change))
    course["quiz_items"].extend(paper)
    course["mock_papers"]=[dict(id="demo-a",title="操作系统 · 进程调度模拟卷 A",minutes=20,total=20,
        basis="原创进程调度示例章节，就绪队列、响应时间、饥饿与非抢占调度。无学校样卷，题型与分值仅作演示。",questions=rows)]
    return course


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        assets=Path(temp)
        draw_figures(assets)
        output=ROOT/"public"/"demo.frev"
        output.parent.mkdir(exist_ok=True)
        pack_course(build(assets),assets,output,teaching=False,generator="finalsprint-demo-v1",version="1.1.0",course_id="finalsprint-demo",title="操作系统 · 进程调度",created_at="2026-12-02T00:00:00Z")
        print(f"已生成 {output.name}，{output.stat().st_size:,} 字节。")
