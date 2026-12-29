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
    Case(2319, 2290, 'English', 'Afrikaans', 'The younger sister borrowed a wool scarf from her older brother. She washed it and returned it before Friday.', 'hymt3'),
    Case(2320, 2291, 'English', 'Icelandic', 'The curator moved one damaged oil painting out of the gallery. Three restored paintings remained in a locked cabinet downstairs.', 'hymt3'),
    Case(2321, 2292, 'English', 'Khmer', 'The coach leaves at twenty past seven in the evening. Arrive at the station twenty minutes before departure.', 'hymt3'),
    Case(2322, 2302, 'English', 'Georgian', 'The library is closed on Tuesday but opens on Thursday at eleven in the morning. Return the blue folder before Saturday.', 'hymt3'),
    Case(2323, 2303, 'English', 'Lithuanian', 'The carpenter brought a wooden bench into the workshop. The baker put four warm rolls on a tray in the kitchen before dusk.', 'hymt3'),
    Case(2324, 2304, 'English', 'Indonesian', 'This morning the electrician repaired a loose switch in the hallway while the mechanic replaced a worn tyre in the garage. Both finished before lunch.', 'hymt3'),
    Case(2325, 2305, 'Finnish', 'English', 'Asiakas jätti silkkihuivin kirjastoon. Hän voi hakea sen vasta maanantaina.', 'hymt3'),
    Case(2326, 2306, 'Turkish', 'English', 'Kardeşim beş defter satın aldı. İkisini komşusuna verecek, üçünü kendisi için saklayacak.', 'hymt3'),
    Case(2327, 2309, 'English', 'Burmese', 'The fisher hung two wet nets on the railing before breakfast. Three empty baskets stayed outside the cabin, while the fishing rods were stored indoors.', 'hymt3'),
    Case(2328, 2310, 'English', 'Swahili', 'The youngest child received four bananas and the oldest received two oranges. After breakfast they gave one pear to their teacher.', 'hymt3'),
)
