"""Hand-written three-step walkthrough. No provider calls or simulated billing."""
from app.scene_checks import extract,audit
from app.story_flow import Beat,Situation,fingerprint

OUTLINE="许禾准备播完最后一场节目。许禾将钥匙还给了林叔。林叔转身离开了广播室。"


def walkthrough():
    states=extract(OUTLINE,1)
    beat=Beat(goal="播完最后十秒",obstacle="她已经把钥匙还了",turn="有人敲门，她停下读稿",
        subtext="她还想听到有人挽留",anchor="钥匙和门把手",aftermath="门外突然安静",
        hook="是谁在敲门？",viewpoint="许禾限知").model_dump()
    scene=Situation(present="许禾在广播室",departed="林叔",objects="钥匙在林叔手里",
        completed="已归还钥匙",unresolved="是否有人会回来",perceptions="许禾以为是林叔",
        reader_gap="敲门者身份尚未证实").model_dump()
    doctor=dict(risks=["用临时停电结束节目会绕开许禾的选择。"],questions=["抢最后一句，还是先开门？","谁能听见沉默？"],
        branches=[dict(direction="停下读稿",cost="听众会以为出了事故",setup="先出现敲门声"),
                  dict(direction="继续播报",cost="错过告别",setup="明确倒计时")])
    samples=["一只飞蛾停在话筒上。她拿指尖赶了两次，没赶走。","林叔站在门外，拿指节轻轻敲着玻璃。一下，又一下。"]
    draft="许禾把钥匙递回去。林叔还站在窗边等着她。门上响了两声。"
    return dict(token="example",revision=0,chapter=1,example=True,branch=0,opinion="保留敲门声",
        doctor=dict(output=doctor),beat=dict(output=beat),approved=beat,situation=scene,
        confirmed_scene=scene,events=states,confirmed_events=states,samples=samples,
        scope="原创教学稿，故意保留两处冲突。",draft=dict(output=draft),
        voice=fingerprint(samples),review=audit(OUTLINE,draft,1,states))
