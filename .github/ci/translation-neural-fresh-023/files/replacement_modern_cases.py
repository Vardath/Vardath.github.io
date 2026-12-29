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
    Case(2173,2059,"English","German","The caretaker gave Mira a wool blanket. She folded it and put it on the bottom shelf in the storage room.","hymt3"),
    Case(2174,2089,"Armenian","English","Անին իր ընկերոջը տվեց երկու գիրք։ Ընկերը խոստացավ վերադարձնել դրանք երկուշաբթի օրը։","multilingual"),
    Case(2175,2100,"Danish","English","Butikken lukker først klokken otte på torsdage. Pakken skal hentes inden næste mandag.","hymt3"),
    Case(2176,2101,"English","Basque","The carpenter left the wooden bench beside the garden gate so the children could sit in the shade. It stayed there until noon.","multilingual"),
    Case(2177,2102,"French","Albanian","Remettez les trois dossiers à Mira plutôt qu'au directeur. Elle en gardera un avant de transmettre les deux autres.","multilingual"),
    Case(2178,2103,"English","Macedonian","The girl hung her wet coat inside the hallway, not outside. She took it down after the snow stopped.","multilingual"),
    Case(2179,2104,"English","Burmese","The fishing boat arrived at the eastern pier before dawn. The cook stayed aboard while the fishermen unloaded the baskets.","hymt3"),
    Case(2180,2106,"English","Swahili","The teacher gave each child a pear, but the two youngest children received an extra orange.","hymt3"),
    Case(2181,2125,"English","Khmer","The ticket price does not include lunch. Keep the payment receipt until you reach the exit.","hymt3"),
    Case(2182,2120,"Russian","English","Из-за тумана паромы оставались у причала до полудня. Пассажиры получили новые билеты на понедельник, а не на вторник.","hymt3"),
    Case(2183,2122,"English","Amharic","The red bicycle belongs to the older sister. Her brother repaired its front wheel but left the rear wheel untouched.","multilingual"),
)
