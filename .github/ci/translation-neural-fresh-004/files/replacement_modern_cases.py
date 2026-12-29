"""Fresh source-only translation holdouts; prior failure category retained as parent."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str='hymt3'
CASES=(
    Case(1857,1829,'English','French',"The librarian found the missing receipt beneath a chair. She returned it to Luc the next evening, not that morning."),
    Case(1858,1830,'Mandarin Chinese','English',"林女士本来打算下星期一去图书馆，但是管理员把会议改到了星期五，所以她昨天退了火车票。"),
    Case(1859,1831,'Spanish','French',"La médica revisó al muchacho y le pidió que no levantara objetos pesados durante tres días."),
    Case(1860,1835,'Korean','English',"민수는 어제 동생에게 자전거를 빌려 주었어요. 동생은 다음 주 월요일에 자전거를 돌려줄 거예요."),
    Case(1861,1836,'Vietnamese','English',"Lan đã gửi cho anh trai ba bức ảnh hôm qua, nhưng chưa gửi bức thứ tư vì máy in bị hỏng."),
    Case(1862,1817,'French','English',"La sœur de Paul a emprunté son appareil photo, mais elle le lui rendra avant midi. Paul n'a donc pas besoin d'en acheter un autre."),
    Case(1863,1837,'English','Japanese',"The medicine was not in the cupboard. Emi put it in the white drawer only after her grandfather had returned."),
    Case(1864,1839,'German','French',"Nora darf ihren alten Ausweis nicht verwenden. Wenn ihr neuer Ausweis bis Dienstag nicht da ist, muss sie ihren Termin verschieben."),
    Case(1865,0,'Dutch','English',"De schilder heeft drie ramen geschilderd, maar het raam aan de achterkant is nog niet droog. Laat dat raam tot morgen dicht."),
    Case(1866,0,'Arabic','English',"وصلت سلمى إلى المحطة قبل أخيها بساعة، لكنها لم تشتر التذكرتين إلا بعد وصوله. سيغادر القطار في المساء."),
    Case(1867,0,'Italian','English',"Il custode le ha prestato due coperte, ma le ha chiesto di restituire soltanto quella blu prima di domenica."),
    Case(1868,0,'English','Turkish',"Jamil had already paid for the broken window. The carpenter must repair it before the shop opens on Thursday, not afterwards."),
)
