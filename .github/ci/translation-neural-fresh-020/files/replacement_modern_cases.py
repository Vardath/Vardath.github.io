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
    Case(2132,2044,"English","Hausa","The market stall sold lentils and sorghum in separate sacks. Three sacks of lentils were sold in the morning, but none of the sorghum.","multilingual"),
    Case(2133,2045,"English","Igbo","The girl borrowed a blue umbrella from her aunt on Monday. She damaged it during the storm and promised to repair it before Friday.","multilingual"),
    Case(2134,2046,"English","Icelandic","The university library keeps rare maps in a locked room downstairs. Visitors may examine the maps, but they must not touch them with wet hands.","hymt3"),
    Case(2135,2047,"English","Khmer","The second bus departs at half past nine. Children under six can travel without paying, but adults must buy a ticket.","hymt3"),
    Case(2136,2073,"English","Ukrainian","The young woman closed the heavy wooden door, but she left the small window open until the room had cooled.","hymt3"),
    Case(2137,2074,"English","Hindi","Do not lift the metal lid until the steam has stopped escaping. Wear thick gloves when you remove it.","hymt3"),
    Case(2138,2075,"English","Vietnamese","The library assistant put the new books on the shelf. The chief librarian asked her to count them again before closing time.","hymt3"),
    Case(2139,2076,"French","English","Bien que la directrice ait déjà signé le formulaire, elle attendra la réponse de sa collègue avant de l'envoyer.","hymt3"),
    Case(2140,2077,"English","Spanish","The mechanic did not hear the warning bell until he had already climbed the stairs. He left his tools upstairs and went back down.","hymt3"),
    Case(2141,2079,"Portuguese","English","A Marta encontrou o casaco do irmão na estação. Ela guardou-o na mochila e prometeu devolvê-lo à noite.","hymt3"),
    Case(2142,2006,"English","Chinese (Han (Traditional variant))","The clock above the library door stopped at four. Leave the copper key beside the window, not under the book.","multilingual"),
    Case(2147,2060,"English","Romanian","The plumber removed the worn rubber gasket from the faucet. He fitted the new gasket before turning the water back on.","hymt3"),
    Case(2148,2062,"Finnish","English","Vuokralainen on luvannut palauttaa avaimet. Hän ehtii käydä täällä vasta maanantaina.","hymt3"),
    Case(2149,2063,"Turkish","English","Kardeşim dün üç bilet aldı. İkisini bana yarın verecek, üçüncüsünü kendisi için saklayacak.","hymt3"),
    Case(2150,2064,"Icelandic","English","Ég þarf að skila bókunum á föstudaginn. Ég fékk þær lánaðar fyrir tveimur vikum.","hymt3"),
    Case(2151,2065,"Tagalog","English","Hindi pa naibabalik ng kapatid ni Lina ang libro. Ibabalik niya ito sa aklatan bukas ng umaga.","hymt3"),
)
