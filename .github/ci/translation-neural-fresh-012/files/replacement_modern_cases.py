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
    Case(1987,0,"English","Japanese","The apprentice did not break the glass. She found it already cracked when she arrived at the workshop."),
    Case(1988,0,"Finnish","English","Emme jättäneet avaimia autoon, vaan annoimme ne naapurille. Hän tuo ne takaisin vasta huomenna."),
    Case(1989,0,"English","Tamil","The teacher gave each child two pencils, except the three children who already had pencils."),
    Case(1990,0,"Turkish","English","Çantayı otobüste unutmadım; onu dün akşam kardeşimin evinde bıraktım. Yarın gidip alacağım."),
    Case(1991,0,"English","Thai","The second bridge is open to pedestrians, but cars must use the first bridge until Monday."),
    Case(1992,0,"Ukrainian","English","Ми замовили не п'ять великих коробок, а три маленькі. Решту грошей повернуть наступного тижня."),
    Case(1993,0,"English","Romanian","If the lock still does not work after cleaning, replace only the spring, not the entire lock."),
    Case(1994,0,"Estonian","English","Kell üheksa polnud veel keegi kohal. Esimene külaline jõudis kohale alles pool tundi hiljem."),
)

