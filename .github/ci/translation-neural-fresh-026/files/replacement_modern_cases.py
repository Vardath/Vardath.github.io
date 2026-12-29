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
    Case(2198,2137,"English","Hindi","Do not loosen the cap until the liquid has cooled completely. Use a dry cloth when you remove the cap.","hymt3"),
    Case(2199,2138,"English","Vietnamese","The senior librarian asked the new assistant to return five maps to the archive before noon.","hymt3"),
    Case(2200,2148,"Finnish","English","Asiakas lupasi tuoda kuitin takaisin. Hän ehtii tulla toimistoon vasta torstaina.","hymt3"),
    Case(2201,2149,"Turkish","English","Kardeşim iki kalem satın aldı. Birini bana verecek, ötekini kendisi için saklayacak.","hymt3"),
    Case(2202,2150,"Icelandic","English","Ég fékk hjólið lánað fyrir þremur dögum. Ég skila því á mánudaginn.","hymt3"),
    Case(2203,2151,"Tagalog","English","Hiniram ng kapatid ni Rosa ang payong kahapon. Ibabalik niya ito sa tindahan sa Biyernes.","hymt3"),
    Case(2204,2161,"English","Malay","The tour guide showed two visitors the silver coins in the glass cabinet. Neither visitor was allowed to touch them.","hymt3"),
    Case(2205,2162,"Turkish","English","Deniz komşusuna iki kavanoz bal verdi. Komşusu birini açtı, diğerini daha sonra kullanmak için sakladı.","hymt3"),
    Case(2206,2163,"Italian","English","Sua sorella è arrivata prima di mezzogiorno. Ha messo il cappotto accanto alla porta.","hymt3"),
    Case(2207,2164,"Hebrew","English","הוא הניח את המפתחות במגירה ואמר שאסור לפתוח אותה לפני יום שני.","hymt3"),
    Case(2208,2165,"English","Afrikaans","The older brother gave his younger sister a cotton shirt. She wore it on Saturday and washed it on Sunday.","hymt3"),
    Case(2209,2166,"English","Belarusian","The eastern road is closed to cars. Pedestrians may use the narrow bridge on the western side.","hymt3"),
    Case(2210,2168,"English","Esperanto","Save the revised building plan in the blue folder. Keep the original sketch on the desk until tomorrow.","hymt3"),
    Case(2211,2174,"Armenian","English","Անին իր ընկերոջը նվիրեց երեք մատիտ։ Ընկերը խոստացավ մեկը տալ իր քրոջը։","hymt3"),
    Case(2212,2175,"Danish","English","Biblioteket åbner først klokken ti om onsdagen. Bøgerne skal afleveres inden fredag.","multilingual"),
    Case(2213,2176,"English","Basque","The gardener put a wooden bench under the apple tree so the visitors could sit in the shade. It stayed there until evening.","multilingual"),
    Case(2214,2188,"English","Arabic","Bring a clean towel to the study and leave the dusty book on the desk. Do not close the door until the visitor leaves.","hymt3"),
)
