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
    Case(2305,2251,"Finnish","English","Asiakas unohti villahuivin lukusaliin. Hän voi noutaa sen vasta perjantaina.","hymt3"),
    Case(2306,2252,"Turkish","English","Kardeşim dört kalem aldı. Üçünü bana verecek, birini kendisi için saklayacak.","hymt3"),
    Case(2307,2253,"Tagalog","English","Hiniram ng kapatid ni Rosa ang dalawang mapa kahapon. Ibabalik niya ang mga ito sa tanggapan sa Biyernes.","hymt3"),
    Case(2308,2254,"English","Malay","The teacher showed five pupils the carved wooden boxes. The pupils were not permitted to open any box until the lesson ended.","hymt3"),
    Case(2309,2275,"English","Burmese","Before the evening meal, the fisher dried the repaired nets on the fence and left two empty baskets beside the shed. The wooden fishing rods remained inside.","hymt3"),
    Case(2310,2276,"English","Swahili","The oldest pupil received three oranges and the youngest received two pears. They gave a mango to the teacher after lunch.","hymt3"),
)
