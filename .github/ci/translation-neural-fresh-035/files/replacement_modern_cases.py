"""Fresh source-only modern holdouts; evaluator-only semantic references remain outside the app."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str="hymt3"
CASES=(
    Case(2311,2300,"Korean","English","지수의 동생이 도서관에서 잡지 다섯 권을 가져왔다. 그중 두 권을 이웃에게 빌려 주고 나머지는 선반에 두었다.","hymt3"),
    Case(2312,2301,"Swahili","English","Mkulima alipeleka vikapu sita vya mapera sokoni. Aliuza vinne kabla ya jioni na akabakiza viwili kwa jirani.","hymt3"),
)
