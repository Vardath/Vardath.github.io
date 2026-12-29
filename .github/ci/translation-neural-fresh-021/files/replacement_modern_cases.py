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
    Case(2152,2066,"Marathi","English","किरणने दुकानातून पाच वह्या आणल्या. त्यांपैकी दोन वह्या किरणने शेजाऱ्यांना दिल्या.","hymt3"),
    Case(2153,2067,"English","Kazakh","Put the signed documents in the upper drawer. Leave the blank forms on the shelf above the desk.","multilingual"),
    Case(2154,2068,"English","Spanish","I left my heavy winter coat upstairs. When I heard the alarm, I followed the others down to the ground floor.","hymt3"),
    Case(2155,2069,"English","French","The wall clock was ten minutes fast. I waited until the meeting ended instead of knocking on the office door.","hymt3"),
    Case(2156,2070,"English","Arabic","For each kilogram of flour, measure half a litre of water. Do not add the yeast until the water has cooled.","hymt3"),
)
