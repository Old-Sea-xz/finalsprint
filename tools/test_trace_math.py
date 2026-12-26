import itertools
import random
import re
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
from trace_math import expand,solve


class TraceTests(unittest.TestCase):
    def test_schedule(self):
        self.assertIn("A[0,2) → B[2,3) → A[3,5)",solve("RR 2 0/4 2/1"))
        self.assertIn("A[0,2) → A[2,4) → B[4,5)",solve("RRold 2 0/4 2/1"))
        self.assertIn("A[0,2) → B[2,3) → A[3,5) → C[5,6)",solve("RRold 2 0/4 1/1 2/1"))
        self.assertIn("A[0,2) → A[2,4) → B[4,6)",solve("SRT 0/4 2/2"))
        self.assertIn("t=5 响应比 B=3, C=2",solve("HRRN 0/5 1/2 4/1"))
        self.assertIn("空闲[1,6)",solve("FCFS 0/1 6/1"))
        rng=random.Random(227)
        for _ in range(32):
            arrivals=[rng.randrange(12) for _ in range(6)]
            durations=[rng.randrange(1,8) for _ in range(6)]
            for method in ("RR 3","RRold 3","SRT","HRRN","FCFS","SJF"):
                answer=solve(method+" "+" ".join(f"{a}/{s}" for a,s in zip(arrivals,durations)))
                trace=re.findall(r"([A-Z]|空闲)\[(\d+),(\d+)\)",answer)
                timeline=[]
                for key,a,b in trace:
                    self.assertEqual(len(timeline),int(a))
                    timeline.extend([key]*(int(b)-int(a)))
                for i,(a,s) in enumerate(zip(arrivals,durations)):
                    name=chr(i+65)
                    self.assertEqual(timeline.count(name),s)
                    t=timeline.index(name)
                    f=len(timeline)-timeline[::-1].index(name)
                    self.assertGreaterEqual(t,a)
                    self.assertIn(f"{name}　{a} / {s} / {t} / {f} / {f-a} / {f-a-s} / {t-a} /",answer)

    def test_pages(self):
        self.assertIn("3. 访1 命中 → [1 2]，队首至队尾 1→2",solve("FIFO 2 1 2 1 3"))
        self.assertIn("3. 访1 命中 → [1 2]，新至旧 1→2",solve("LRU 2 1 2 1 3"))
        self.assertIn("清零框0→1 后选框0",solve("CLOCK 2 1 2 3"))
        self.assertIn("换前各页下次访问序号 1→4 2→无",solve("OPT 2 1 2 3 1"))
        self.assertIn("4. 访3 淘汰2 → [1 3]",solve("LRU 2 1 2 1 3"))
        self.assertIn("4. 访3 淘汰1 → [3 2]",solve("FIFO 2 1 2 1 3"))
        self.assertIn("4. 访3 淘汰1 → [3 2]，使用位10，指针1",solve("CLOCK 2 1 2 1 3"))
        self.assertIn("6. 访6 淘汰4 → [5 6]，使用位11，指针0",solve("CLOCK 2 1 2 3 4 5 6"))
        self.assertIn("3. 访3 淘汰1",solve("OPT 2 1 2 3"))
        # 穷举所有合法淘汰路径找最少缺页次数
        def faults(q,s):
            if not q:
                return 0
            x,*tail=q
            if x in s:
                return faults(tail,s)
            if len(s)<2:
                return 1+faults(tail,s|{x})
            return 1+min(faults(tail,(s-{y})|{x}) for y in s)
        for seq in itertools.product("123",repeat=5):
            self.assertIn(f"缺页{faults(seq,set())}次",solve("OPT 2 "+" ".join(seq)))

    def test_bank(self):
        self.assertIn("试分配后 Available=[0]",solve("REQUEST A/1 1 1/2 1/2"))
        self.assertIn("可批准请求",solve("REQUEST A/1 1 1/2 1/2"))
        self.assertIn("撤销试分配",solve("REQUEST A/1 1 1/3 1/2"))
        self.assertIn("报错",solve("REQUEST A/2 1 1/2 1/2"))
        self.assertIn("等待",solve("REQUEST A/2 1 1/3 1/2"))
        for expr in ("REQUEST A/1","REQUEST C/1 1 0/1","REQUEST A/1 0,0 0,0/0,0"):
            with self.assertRaises(ValueError):
                solve(expr)
        rng=random.Random(241)
        for _ in range(100):
            a=[rng.randrange(1,5) for _ in range(4)]
            avail=rng.randrange(4)
            m=[rng.randint(x,sum(a)+avail) for x in a]
            safe=any(all(m[i]<=avail+sum(a[j] for j in order[:k+1]) for k,i in enumerate(order))
                     for order in itertools.permutations(range(4)))
            result=solve(f"BANK {avail} "+" ".join(f"{x}/{y}" for x,y in zip(a,m)))
            self.assertEqual("安全序列" in result,safe)
        self.assertIn("状态不安全",solve("BANK 0,0 1,0/1,1 0,1/1,1"))
        self.assertIn("Work=[2, 0]+[0, 2]=[2, 2]",solve("BANK 2,0 1,0/1,1 0,2/2,2"))

    def test_storage(self):
        self.assertIn("各原区剩余[0, 0, 6]",solve("FF 4,4,6 4,4"))
        self.assertIn("各原区剩余[6, 0, 4]",solve("BF 6,4,4 4,7"))
        self.assertIn("各原区剩余[0, 6, 1]",solve("WF 6,6,1 6"))
        for method,expected in (("LOOK+",9),("LOOK-",9),("SCAN+",15),("SCAN-",11),
                                ("CSCAN+",17),("CLOOK+",9),("SSTF",9),("DISK",9)):
            self.assertIn(f"={expected} 磁道",solve(f"{method} 10 4 1 7"))
        self.assertIn("4→4→4→7",solve("SCAN+ 10 4 4 4 7"))
        self.assertIn("4→7→10→0→1",solve("CSCAN+ 10 4 1 7 0"))
        self.assertIn("4→1→0→10→7",solve("CSCAN- 10 4 1 7 0"))
        self.assertIn("4→1→8→7",solve("CLOOK- 10 4 1 7 8"))

    def test_guard(self):
        for x in ("RR 0 1/3","RR 1 0/999999","FCFS -1/3","BANK 0 1/2","BANK 0,1 1/2",
                  "FIFO 0 1","SCAN+ 2 0 3","FF 4,5 0,6","touch x"," "):
            with self.assertRaises(ValueError):
                expand("@["+x+"]")

if __name__=="__main__":
    unittest.main()
