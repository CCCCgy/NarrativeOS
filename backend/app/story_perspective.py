"""Author-owned labels. Only explicitly approved atomic assertions may cross views."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator


class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True,strict=True)


class Atom(Strict):
    text: str=Field(min_length=1,max_length=180,pattern=r"^[^\r\n]+$")
    chapter: int=Field(ge=1,le=999999)
    visible_to: list[str]=Field(default_factory=list,max_length=40)
    status: Literal["KNOWN","BELIEVED","SUSPECTED","MISBELIEVED","UNKNOWN"]="KNOWN"
    approved: bool=False
    concealed: bool=False


class Card(Strict):
    id: str=Field(pattern=r"^[a-z0-9]{1,40}$")
    name: str=Field(min_length=1,max_length=20)
    chapter: int=Field(default=1,ge=1,le=999999)
    core_drive: str=Field(default="",max_length=180)
    boundaries: str=Field(default="",max_length=180)
    voice_rules: str=Field(default="",max_length=180)
    beliefs: list[Atom]=Field(default_factory=list,max_length=100)
    approval: Literal["candidate","confirmed"]="candidate"


class Room(Strict):
    revision: int=Field(default=0,ge=0)
    outline: str=Field(default="",max_length=4000)
    cards: list[Card]=Field(default_factory=list,max_length=30)
    scene: list[Atom]=Field(default_factory=list,max_length=100)

    @model_validator(mode="after")
    def check_labels(self):
        ids={x.id for x in self.cards}
        if len(ids)!=len(self.cards) or len({x.name for x in self.cards})!=len(ids):
            raise ValueError("Duplicate identity")
        for a in self.scene:
            if set(a.visible_to)-ids-{"READER"} or a.status!="KNOWN":
                raise ValueError("Invalid audience")
        for c in self.cards:
            if any(a.visible_to!=[c.id] for a in c.beliefs):
                raise ValueError("Private belief must have one owner")
        return self


def project(room,view,actor,cutoff):
    if view not in {"AUTHOR","READER","CHARACTER"} or cutoff<1:
        raise ValueError("Invalid view")
    owner=view=="AUTHOR"
    subject=actor if view=="CHARACTER" else view
    payload={"场景":[],"人物":[]}
    blocked=[]
    if owner:
        payload["作者大纲"]=room.outline
    for atom in room.scene:
        if (atom.approved and atom.chapter<=cutoff and
                (owner or (subject in atom.visible_to and not atom.concealed))):
            payload["场景"].append(atom.text)
        else:
            blocked.append(atom.text)
    for c in room.cards:
        allowed=c.approval=="confirmed" and c.chapter<=cutoff and (owner or view=="CHARACTER" and c.id==actor)
        if not allowed:
            blocked.extend(a.text for a in c.beliefs)
            continue
        info=dict(姓名=c.name,动机=c.core_drive,底线=c.boundaries,声线=c.voice_rules,认知=[])
        for a in c.beliefs:
            if not a.approved or a.chapter>cutoff or (not owner and a.status=="UNKNOWN"):
                blocked.append(a.text)
                continue
            if owner:
                info["认知"].append(dict(内容=a.text,状态=a.status,隐瞒=a.concealed))
            else:
                label={"SUSPECTED":"怀疑","KNOWN":"知道"}.get(a.status,"相信")
                info["认知"].append({label:a.text,"不愿公开":a.concealed})
        payload["人物"].append(info)
    if view=="CHARACTER" and len(payload["人物"])!=1:
        raise ValueError("Select a confirmed character within the cutoff")
    if view=="READER" and not payload["场景"]:
        raise ValueError("No reader-visible facts")
    # Only counts leave the compiler. Author preview recomputes blocked items locally.
    return payload,dict(view=view,cutoff=cutoff,blocked=len(blocked),tools=False)
