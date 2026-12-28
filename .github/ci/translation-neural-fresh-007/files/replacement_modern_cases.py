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
    Case(1889,1872,'Indonesian','English',"Bima meminjamkan dua buku kepada adiknya kemarin. Adiknya belum mengembalikan buku kedua karena masih membacanya."),
    Case(1890,1877,'Korean','English',"민서는 어제 동생에게 자전거를 빌려주었다. 동생은 수업이 끝나면 자전거를 돌려줄 것이다."),
    Case(1891,1878,'Vietnamese','English',"Lan đã gửi cho chị gái ba bức ảnh sáng nay, nhưng chưa gửi bức thứ tư vì máy in chưa được sửa."),
    Case(1892,1879,'English','Japanese',"The keeper left the gate locked until the last visitor had gone. Only then did she unlock it."),
    Case(1893,1880,'German','French',"Noah legte seinen Personalausweis auf den Schalter, nicht seinen Reisepass. Seine Schwester musste draußen warten."),
    Case(1894,1883,'English','German',"The librarian borrowed five reference books and returned only four. She will bring back the fifth before the library closes."),
)
