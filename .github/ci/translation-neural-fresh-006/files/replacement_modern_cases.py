"""New source-only holdouts for distinct prior failure categories."""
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
    Case(1872,1840,'Indonesian','English',"Dina menyerahkan tiga kunci kepada adiknya pagi tadi. Adiknya belum mengembalikan kunci ketiga karena pintu belakang masih terkunci."),
    Case(1873,1842,'Persian','English',"مینا نامه را روی میز خواهرش گذاشت، نه روی میز خودش. او از خواهرش خواست که پاکت را تا فردا باز نکند."),
    Case(1874,1843,'English','Zulu',"Put seven empty baskets behind the barn. If it rains tonight, carry only the smallest basket inside.",'multilingual'),
    Case(1875,1844,'English','Mongolian',"The eastern gate is open, but the western gate is locked. The caretaker will open it tomorrow afternoon.",'multilingual'),
    Case(1876,1857,'English','French',"Mara finished the drawing that afternoon. She showed it to her aunt the following morning, not that evening."),
    Case(1877,1860,'Korean','English',"지우는 지난 금요일에 동생에게 우산을 빌려 주었어요. 동생은 비가 그치면 우산을 돌려줄 거예요."),
    Case(1878,1861,'Vietnamese','English',"Mai đã gửi cho chị gái hai cuốn sách tuần trước, nhưng chưa gửi cuốn thứ ba vì địa chỉ chưa đúng."),
    Case(1879,1863,'English','Japanese',"The children waited outside. Their teacher unlocked the door only after the bell had stopped ringing."),
    Case(1880,1864,'German','French',"Lena muss ihren Ausweis am Empfang zeigen. Sie braucht keinen Reisepass, aber sie darf ihren Termin nicht vergessen."),
    Case(1881,1865,'Dutch','English',"De achterste deur is pas geverfd en nog nat. Houd de deur dicht totdat de schilder terugkomt."),
    Case(1882,1868,'English','Turkish',"The mechanic has already received payment for the damaged bicycle. She must repair it by Wednesday, not merely inspect it."),
    Case(1883,0,'English','German',"The gardener borrowed four tools, but only returned three. She will return the remaining tool before the shop closes."),
)
