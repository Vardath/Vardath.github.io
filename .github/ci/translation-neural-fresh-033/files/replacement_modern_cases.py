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
    Case(2296,2259,"English","Esperanto","Place the approved basement floor plan inside the blue folder. Leave the outdated sketch on the top shelf until Monday.","hymt3"),
    Case(2297,2261,"Danish","English","Svømmehallen åbner først klokken otte om lørdagen. De lånte håndklæder skal afleveres inden tirsdag.","hymt3"),
    Case(2298,2262,"English","Basque","The gardener moved a wooden bench beside the pond so the visitors could rest in the shade. The bench remained beside the pond until dusk.","hymt3"),
    Case(2299,2265,"Indonesian","English","Adiknya membawa tiga buku ke perpustakaan. Satu dipinjamkan kepada temannya, sedangkan dua lainnya disimpan untuk besok.","hymt3"),
    Case(2300,2266,"Korean","English","민수의 동생이 학교에서 공책 세 권을 가져왔다. 친구에게 한 권을 빌려 주고 나머지는 가방에 넣었다.","hymt3"),
    Case(2301,2271,"Swahili","English","Mfanyabiashara alipeleka vikapu vinne vya maembe sokoni. Aliuza vikapu vitatu kabla ya mchana na akabakiza kimoja kwa jirani yake.","hymt3"),
    Case(2302,2272,"English","Georgian","The museum is closed on Thursday but opens on Saturday at ten in the morning. Return the green booklet before Monday.","hymt3"),
    Case(2303,2273,"English","Lithuanian","The baker delivered a tray of warm bread to the inn. The carpenter carried three wooden stools into the hall later that evening.","hymt3"),
    Case(2304,2274,"English","Indonesian","Yesterday the mechanic fixed a damaged wheel in the garage, while the electrician replaced a broken lamp in the workshop. Both finished before noon.","hymt3"),
)
