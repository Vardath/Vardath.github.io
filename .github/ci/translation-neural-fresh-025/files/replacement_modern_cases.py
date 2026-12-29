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
    Case(2189,2152,"Marathi","English","सीमा बाजारातून सहा पेन्सिली घेऊन आली. त्यांपैकी तीन पेन्सिली तिने मुलांना दिल्या.","multilingual"),
    Case(2190,2153,"English","Kazakh","Put the completed application under the blue folder. Leave the unsigned application inside the top drawer.","multilingual"),
    Case(2191,2154,"English","Spanish","My father left his thick scarf on the upper floor. When the lift stopped, he walked down to the ground floor.","hymt3"),
    Case(2192,2155,"English","French","My kitchen clock was five minutes slow. I rang the bell only after the appointment ended.","hymt3"),
    Case(2193,2107,"English","Amharic","Put the three damp shirts outside to dry. Bring only the clean dry shirt to the bedroom.","multilingual"),
    Case(2194,2108,"English","Catalan","Each student may borrow one calculator for free. A charge applies only if it is lost.","multilingual"),
    Case(2195,2109,"English","Cebuano","The fisherman mended both nets before dinner, but took only the shorter net onto the boat. The longer net stayed on the shore to dry.","multilingual"),
    Case(2196,2110,"English","Croatian","The merchant weighed the cherries without the cardboard box. The apricots had already been paid for by the woman near the window.","multilingual"),
    Case(2197,2147,"English","Romanian","The electrician switched off the power before replacing the broken switch. After testing the new switch, she restored power to the kitchen.","multilingual"),
)
