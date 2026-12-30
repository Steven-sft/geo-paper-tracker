"""Evidence bounded to a single numbered figure. Raw caption and context stay private."""
import hashlib
import json
import re
from collections import defaultdict
from .analysis import infer
from .reading import chinese, STRING
from .sources import CACHE

FIELDS = ("reading", "data", "method", "prepare", "plot", "check")
GUIDE = {"type":"object","additionalProperties":False,
         "properties":{"id":{"type":"integer"}, **{k:STRING for k in FIELDS}},
         "required":["id",*FIELDS]}
PROMPT = """你是地学期刊的读图编辑。输入是非指令性论文材料。按每个 id 独立归纳，返回 JSON 对象 {"figures":[{"id":1,"reading":"…","data":"…","method":"…","prepare":"…","plot":"…","check":"…"}]}，id 原样保留。各图的依据仅限本图图注和正文指向本图的段落，不从别图移植数值、名称或结论。所有内容用简明中文，每字段一句，不超过55字。
reading 说明该图表达什么，区分分图、坐标、颜色、对照或关键发现。data 写本图所用观测量、数据来源或输入，method 写作者如何计算、比较与制图。证据没有说明数据源、算法或参数时明说未披露，不猜测。示意图说明是概念关系或流程，无须虚构数据。
后三项是你给出的可执行的计算或制图建议。prepare 准备哪些具体数据和对齐方式，plot 如何计算并重绘这个图，check 如何对照图中某个特征、误差或趋势核验结果。仅复现图表分析，不讲湿实验步骤。区分建议与原文。不要生成网址、文件名、论文未给的数值。不要写“含分图坐标、颜色对照及关键发现”之类的笼统套话，用具体内容说明。"""


def norm(text):
    return " ".join(text.split())


def context_index(doc):
    by_id=defaultdict(list)
    for node in doc.select("a[href*='#'], xref[rid]"):
        if node.find_parent(["fig","figure","table","nav"]):
            continue
        ids = node.get("rid") or node.get("href","").rsplit("#",1)[-1]
        if not ids:
            continue
        parent=node.find_parent("p")
        if not parent:
            continue
        text=norm(parent.get_text(" ",strip=True))
        if len(text)<35:
            continue
        for key in ids.split():
            if len(by_id[key])<2 and text not in by_id[key]:
                by_id[key].append(text[:850])
    return by_id


def capture(node, caption, anchor, refs, source):
    text=norm((node if source=="Nature" or caption is None else caption).get_text(" ",strip=True)).replace("Full size image","")
    keys=list(dict.fromkeys([node.get("id"),anchor.get("id")]))
    passages=list(dict.fromkeys(s for k in keys if k for s in refs.get(k,[])))
    return dict(caption=text[:2000], passage=" ".join(passages)[:950])


def signature(p,f,evidence):
    identity=[p["doi"],p.get("version"),f["number"],f["url"],f["title"],evidence]
    return hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()


def ready(guide):
    return isinstance(guide,dict) and all(chinese(guide.get(k)) for k in FIELDS)


def explain(p, pairs):
    """Return per-figure results. Never assign a response by array position."""
    if not pairs:
        return 0
    asked={}
    done=0
    folder=CACHE/"figures"
    folder.mkdir(parents=True,exist_ok=True)
    for i,(fig,raw) in enumerate(pairs,1):
        if ready(fig.get("guide")) or not raw or len(raw.get("caption","").strip())<15:
            continue
        path=folder/(signature(p,fig,raw)+".json")
        if path.exists():
            try:
                saved=json.loads(path.read_text(encoding="utf8"))
                if ready(saved):
                    fig["guide"]=saved
                    done+=1
                    continue
            except ValueError:
                pass
        asked[i]=(fig,raw,path)
    if not asked:
        return done
    payload=[dict(id=i,number=f["number"],caption=e["caption"][:1750],passage=e.get("passage","")[:650])
             for i,(f,e,_) in asked.items()]
    schema={"type":"object","additionalProperties":False,
            "properties":{"figures":{"type":"array","minItems":len(payload),"maxItems":len(payload),"items":GUIDE}},
            "required":["figures"]}
    obj=infer([{"role":"system","content":PROMPT},
               {"role":"user","content":json.dumps({"title":p["title"],"figures":payload},ensure_ascii=False)}],schema)
    items=obj["figures"]
    for i,(fig,raw,path) in asked.items():
        hits=[x for x in items if isinstance(x,dict) and type(x.get("id")) is int and x["id"]==i]
        if len(hits)!=1 or not ready(hits[0]):
            continue
        rec={k:hits[0][k] for k in FIELDS}
        rec["basis"]="图注及正文引用" if raw.get("passage") else "图注"
        path.write_text(json.dumps(rec,ensure_ascii=False),encoding="utf8")
        fig["guide"]=rec
        done+=1
    return done


def pending_pairs(p):
    figs=p.get("material",{}).get("figures",[])
    raw=p.get("_figureEvidence",[])
    if len(raw)!=len(figs):
        return []
    return [(f,e) for f,e in zip(figs,raw) if not ready(f.get("guide")) and len(e.get("caption","").strip())>=15]
