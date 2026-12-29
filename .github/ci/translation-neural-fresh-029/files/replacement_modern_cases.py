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
    Case(2263,2214,"English","Arabic","Wipe the dusty shelf with a damp cloth before you put the lamps back. Do not lock the room until the electrician has finished.","hymt3"),
    Case(2264,2227,"English","Fijian","The inn offers each guest two pieces of bread free of charge. A cup of tea costs three dollars.","multilingual"),
    Case(2265,2228,"Indonesian","English","Adiknya membawa dua payung ke kantor. Satu dipinjamkan kepada temannya, sedangkan yang lain disimpan untuk digunakan besok.","hymt3"),
    Case(2266,2229,"Korean","English","지수의 동생이 창고에서 우산 두 개를 가져왔다. 친구에게 하나를 빌려 주고 나머지는 집에 두었다.","hymt3"),
    Case(2267,2219,"English","Hausa","The farmer bought two sacks of millet and one sack of dried beans. She stored the millet under the tall shelf and the beans beside the small cupboard.","multilingual"),
    Case(2268,2220,"English","Igbo","One boy carried a green umbrella to his uncle. Two girls brought the folded blankets inside before the storm.","multilingual"),
    Case(2269,2221,"English","Icelandic","The curator stored the old map in a narrow cabinet downstairs. The newer maps remained in the exhibition room.","hymt3"),
    Case(2270,2222,"English","Khmer","The bus leaves at half past six in the evening. Arrive at the station twenty minutes before departure.","multilingual"),
)
