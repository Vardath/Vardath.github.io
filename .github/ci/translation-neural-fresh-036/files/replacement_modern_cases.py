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
    Case(2313, 2296, 'English', 'Esperanto', 'Keep the revised basement floor plan in the red folder. Put the original drawing on the second shelf until Thursday.', 'multilingual'),
    Case(2314, 2297, 'Danish', 'English', 'Museet åbner først klokken ni om søndagen. De lånte lydguider skal afleveres inden onsdag.', 'hymt3'),
    Case(2315, 2298, 'English', 'Basque', 'The carpenter placed a narrow wooden bench beside the pond so the children could sit in the shade. It stayed there until sunset.', 'multilingual'),
    Case(2316, 2299, 'Indonesian', 'English', 'Adik Rani membawa empat majalah ke sekolah. Dua dipinjamkan kepada tetangganya, sedangkan dua lainnya disimpan sampai Jumat.', 'hymt3'),
    Case(2317, 2307, 'Tagalog', 'English', 'Hiniram ng kapatid ni Lira ang tatlong aklat kahapon. Ibabalik niya ang mga ito sa silid-aklatan sa Martes.', 'hymt3'),
)
