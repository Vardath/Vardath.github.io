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
    Case(2329, 2311, 'Korean', 'English', '민수의 동생은 서점에서 공책 네 권을 가져왔다. 그중 한 권을 친구에게 빌려 주고 나머지는 책상 위에 두었다.', 'hymt3'),
    Case(2330, 2312, 'Swahili', 'English', 'Mkulima alipeleka vikapu vinne vya mapera dukani. Aliuza vitatu kabla ya mchana na akabakiza kimoja kwa jirani.', 'hymt3'),
)
