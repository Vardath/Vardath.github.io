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
    Case(2282,2263,"English","Arabic","Brush the cobwebs from the cabinet before putting the glass bowls inside. Lock the garden gate only after the gardener leaves.","hymt3"),
    Case(2283,2264,"English","Fijian","The first bowl of soup is free. The second bowl costs four dollars, but drinking water is free.","multilingual"),
    Case(2284,2267,"English","Hausa","The shopkeeper put the rice under the counter and the baskets of tomatoes on the top shelf. No rice was sold that morning.","multilingual"),
    Case(2285,2268,"English","Igbo","The woman lent her cousin a red raincoat. Her two brothers carried the blankets inside before the rain began.","multilingual"),
    Case(2286,2245,"English","Cebuano","The sailor patched three torn sails before the evening meal. He hung the largest sail on the fence to dry and carried the other two aboard the ship.","hymt3"),
    Case(2287,2250,"English","Vietnamese","The head librarian asked two apprentices to catalogue four manuscripts. They returned the manuscripts to the reading room on Tuesday.","hymt3"),
    Case(2288,2255,"Turkish","English","Deniz komşusuna dört şişe zeytinyağı verdi. Komşusu üçünü kullandı, birini gelecek ay için sakladı.","hymt3"),
    Case(2289,2256,"Italian","English","Suo fratello è arrivato prima di pranzo. Ha lasciato il cappotto vicino alla porta.","hymt3"),
    Case(2290,2257,"English","Afrikaans","The eldest brother gave his younger sister a cotton scarf to wash. She returned it on Wednesday.","hymt3"),
    Case(2291,2269,"English","Icelandic","The museum curator kept the damaged painting in a small cupboard upstairs. The two restored paintings stayed in the main gallery.","hymt3"),
    Case(2292,2270,"English","Khmer","The ferry departs at a quarter past eight in the morning. Be at the pier fifteen minutes before departure.","hymt3"),
)

