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
    Case(2119,2082,"Dutch","English","De tuinman heeft drie jonge perenbomen geplant. Hij gaf ze elke ochtend water totdat de regen begon."),
    Case(2120,2083,"Russian","English","Из-за сильного ветра паромы не вышли из порта. Пассажиры купили новые билеты на субботу, а не на воскресенье."),
    Case(2121,1984,"Urdu","English","زینب نے دو پرانی کتابیں خریدیں۔ اس نے ایک کتاب اپنی چھوٹی بہن کو دی اور دوسری جمعہ تک اپنے پاس رکھے گی۔"),
    Case(2122,1985,"English","Amharic","The blue cart belongs to the younger sister. Her brother replaced the rear wheel but did not replace the front wheel."),
    Case(2123,2048,"French","German","Avant de partir, Camille a confié trois enveloppes à sa voisine. Elle lui a demandé de remettre seulement la petite enveloppe au facteur."),
    Case(2124,2051,"Italian","French","Il direttore ha chiesto alla nuova impiegata di consegnare il rapporto entro martedì pomeriggio, non prima di lunedì."),
    Case(2125,1983,"English","Khmer","The entrance fee does not include the boat ride. Keep your receipt until you leave the park."),
    Case(2126,2050,"Spanish","Portuguese","No cierres el taller hasta que vuelva la encargada. La escalera de metal es más alta que la de madera."),
)
