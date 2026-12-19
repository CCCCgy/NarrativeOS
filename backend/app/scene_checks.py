"""Local, conservative Chinese scene checks. Inputs are author material, never model memory."""
from hashlib import sha256
import re

# Recognise explicit events only. Preserve the entire supporting sentence.
ITEM = r"[\u4e00-\u9fff]{1,8}?"
PERSON = r"[\u4e00-\u9fff]{2,4}"
RULES = {
    "RETURNED": rf"(?:把|将)(?P<item>{ITEM})(?:归还给|还给|递还给)了?(?P<holder>{PERSON})(?=[，。！？；\s]|$)",
    "CONSUMED": rf"(?:把|将|喝下了?|服下了?)(?:里面的|那瓶|一瓶|最后一瓶)?(?P<item>[\u4e00-\u9fff]{{0,5}}(?:药剂|药水|药片|解药|饮料|药丸))(?:给?(?:灌|喝|吞|吃|用)了?(?:下去|掉|完))?",
    "EXIT": rf"(?:^|[，。！？”])(?P<item>[一-鿿]{{2,3}}?)(?:(?:收拾完东西后|说完|闻言)，)?(?:已经|匆匆|转身|独自|快步|随后)?(?:离开了|走出了|退出了|驶离了)(?P<place>[\u4e00-\u9fff]{{1,8}})(?=[，。！？；\s]|$)",
    "PICKED": rf"(?:捡起|拾起)了?(?:地上的|路旁的|掉在地上的|那部|那只)?(?P<item>{ITEM})(?=[，。！？；\s]|$)",
    "ACCEPTED": rf"从(?P<previous>{PERSON})手里接过了?(?:那支|那份|那个|那本|那把|那张)?(?P<item>{ITEM})(?=[，。！？；\s]|$)",
    "TAKEN": rf"(?:拿出|掏出|摸出)了?(?:他的|她的|一个|一张|一根|一部|那只)?(?P<item>{ITEM})(?=[，。！？；]|打开)",
    "HELD": rf"(?:手里拿着|握着|手中握着)(?P<item>{ITEM})(?=的|[，。！？；\s]|$)",
}
LABELS={"TAKEN":"已取出","RETURNED":"已归还","CONSUMED":"已消耗","EXIT":"已离场","PICKED":"已拾起","ACCEPTED":"已接过","HELD":"持有"}
SENTENCE=re.compile(r"[^。！？；\n]+[。！？；]*")


def source(text, start, end, chapter, blocks):
    quote=text[start:end]
    evidence=dict(quote=quote,chapter=chapter,start=start,end=end,kind="material")
    if len(quote)<6:
        return evidence
    hits=[(b,b["text"].index(quote)) for b in blocks if quote in b["text"]]
    if len(hits)==1 and hits[0][0]["text"].count(quote)==1:
        b,at=hits[0]
        offset=b["offset"]+at
        evidence.update(kind="book",book=b["version"],block=b["id"],
                        offset=offset,stop=offset+len(quote))
    return evidence


def sentences(text):
    for s in SENTENCE.finditer(text):
        value=s.group().strip()
        if value:
            start=s.start()+len(s.group())-len(s.group().lstrip())
            yield start,value


def extract(text,chapter,blocks=()):
    latest={}
    for start,s in sentences(text):
        for kind,pattern in RULES.items():
            for m in re.finditer(pattern,s):
                if re.search(r"还没|没有|别|不要|没|想|准备|打算|如果|要是|计划|能否|是否|尚未|未曾",s[max(0,m.start()-6):m.start()]):
                    continue
                if kind=="CONSUMED" and m[0][0] in "把将" and not m[0].endswith(("下去","掉","完")):
                    continue
                item=m["item"]
                if item in {"匆匆","转身","快步","随后","已经","还是","此时","独自"}:
                    continue
                receiver=re.search(r"(?:^|[，”])([一-鿿]{2,3}?)(?:还是|终于|随后)?$",s[:m.start()])
                held=receiver[1] if receiver and kind in {"ACCEPTED","TAKEN","PICKED","HELD"} else ""
                key=sha256(f"{chapter}|{start}|{kind}|{m[0]}".encode()).hexdigest()[:16]
                if held in {"同时他","同时她","接着","然后","随后","此时","转身","终于","随即"}:
                    held=""
                latest[item]=dict(id=key,action=kind,label=LABELS[kind],entity=item,
                    holder=m.groupdict().get("holder") or held,previous=m.groupdict().get("previous") or "",
                    location=m.groupdict().get("place") or "",
                    evidence=source(text,start,start+len(s),chapter,blocks))
    return sorted(latest.values(),key=lambda x:x["evidence"]["start"])[-12:]


def conflict(state,draft):
    action=state["action"]
    entity=re.escape(state["entity"])
    pattern={
        "RETURNED":rf"{entity}.{{0,8}}(?:递回|还给|归还|交回|递还)|(?:归还|递回)了?.{{0,4}}{entity}",
        "CONSUMED":rf"(?:摸出|拿出|取出|喝下|服下|掏出|吞下).{{0,12}}{entity}|{entity}.{{0,6}}(?:喝下|灌下|吞下)",
        "EXIT":rf"{entity}.{{0,6}}(?:仍|还|依然).{{0,5}}(?:坐|站|留|等|在)",
        "PICKED":rf"(?:拾起|捡起).{{0,10}}{entity}",
        "ACCEPTED":rf"{entity}.{{0,6}}(?:递给|递到|塞给)",
        "TAKEN":rf"(?:拿出|掏出|摸出).{{0,8}}{entity}",
        "HELD":rf"(?:捡起|拾起).{{0,8}}{entity}",
    }[action]
    for start,s in sentences(draft):
        if action in {"TAKEN","PICKED","HELD"} and entity in s and re.search("放回|收起|掉落|落在|塞回",s):
            break
        if action=="EXIT" and entity in s and re.search("回到|折返",s):
            break
        if re.search(r"回想|想起|刚才|之前|回忆|没有|并未|另一|第二|新的一|又拿回|折返|回到",s):
            continue
        if action=="RETURNED" and entity in s and re.search("拿回|接回|要回|取回",s):
            break
        if action=="EXIT" and entity in s and re.search("回来|返回|进门",s):
            break
        if action=="ACCEPTED" and len(entity)>=3 and re.search(entity[-1]+r".{0,6}(?:递给|递到|塞给)",s):
            return start,s,"相似物件再次递出，请核对是否同一件"
        if re.search(pattern,s):
            return start,s,"请核对物件、人物或动作是否已在前文发生变化"
        if action=="CONSUMED" and "试管" in state["evidence"]["quote"] and "口袋" in s and "试管" in s:
            return start,s,"内容物已消耗，请核对容器是否已放回口袋"


def audit(text,draft,chapter,states,blocks=()):
    alerts=[]
    for state in states:
        hit=conflict(state,draft)
        if hit:
            start,s,reason=hit
            alerts.append(dict(state=state["id"],reason=reason,start=start,end=start+len(s),
                               sentence=s,evidence=state["evidence"]))
    for start,s in sentences(draft):
        if len(s)<14:
            continue
        # Catch a copied paragraph even if the generation clipped its first characters.
        excerpt=s[:100]
        at=text.rfind(excerpt)
        if at>=0:
            alerts.append(dict(state="",reason="草稿复用了前文长句，请核对是否有意回放",
                               start=start,end=start+len(s),sentence=s,
                               evidence=source(text,at,at+len(excerpt),chapter,blocks)))
    return dict(states=states,alerts=alerts,chapter=chapter,
                draft_hash=sha256(draft.encode()).hexdigest(),source_hash=sha256(text.encode()).hexdigest())
