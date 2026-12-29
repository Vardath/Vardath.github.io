# Source-only fresh modern holdouts. Independent semantic rubrics remain separate.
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
    Case(2348, 2344, 'Afrikaans', 'English', 'Die tuinier het vier nat handdoeke op die wasgoedlyn gehang. Sy het die droë lakens voor sononder ingedra.'),
    Case(2349, 2345, 'Afrikaans', 'English', 'Die oudste seun het sy buurvrou se skopgraaf vandag geleen. Hy moet dit eers oormôre terugbring.'),
    Case(2350, 2346, 'Icelandic', 'English', 'Tvær bláar skálar voru í lokuðum kassa. Kennarinn tók aðeins óskemmda skálina úr kassanum.'),
    Case(2351, 2327, 'English', 'Burmese', 'Place three empty baskets beside the fishing nets. Leave the wooden rods in the small boat until sunset.', 'multilingual'),
    Case(2352, 2328, 'English', 'Swahili', 'Put two bananas and three pears in the green basket. Give the oranges to your younger sister after breakfast.', 'multilingual'),
)
