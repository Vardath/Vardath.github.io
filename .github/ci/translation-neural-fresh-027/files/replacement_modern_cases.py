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
    Case(2219,2132,"English","Hausa","The woman bought millet and dried beans at the market. She put the millet in the tall jar and the beans in the short one.","multilingual"),
    Case(2220,2133,"English","Igbo","One girl brought a red umbrella to her aunt. Two boys were carrying the folded chairs.","multilingual"),
    Case(2221,2134,"English","Icelandic","The librarian kept the rare photograph in a small cabinet downstairs. The ordinary photographs stayed in the reading room.","hymt3"),
    Case(2222,2135,"English","Khmer","The meeting begins at half past seven in the morning. Please arrive fifteen minutes before it starts.","multilingual"),
    Case(2223,2157,"Swahili","English","Mwalimu alichukua vitabu vitatu. Atavirudisha kwenye maktaba kesho.","hymt3"),
    Case(2224,2158,"English","Georgian","The visitor borrowed a small notebook from the librarian. It must be returned on Thursday, not Wednesday.","hymt3"),
    Case(2225,2159,"English","Lithuanian","The baker bought two bags of rye flour and one bag of wheat flour. Neither bag of rye flour has been opened.","hymt3"),
    Case(2226,2160,"English","Indonesian","The plumber turned off the water before replacing the damaged pipe joint. The tap must remain closed until the repair is complete.","hymt3"),
    Case(2227,2169,"English","Fijian","Every guest receives one bowl of soup without paying. A second bowl costs two dollars.","multilingual"),
    Case(2228,2170,"Indonesian","English","Adiknya membeli tiga buku. Dua buku diberikan kepada temannya, dan satu disimpan untuk dirinya sendiri.","hymt3"),
    Case(2229,2171,"Korean","English","민수의 동생이 가방을 가져왔다. 가방을 의자 밑에 두고 내일 다시 오겠다고 말했다.","hymt3"),
    Case(2230,2178,"English","Macedonian","The woman left her long wool coat beside the door. Her child hung the short jacket in the hall.","hymt3"),
    Case(2231,2179,"English","Burmese","The workers unloaded three baskets from the boat. They left the two fishing nets on the boat until evening.","multilingual"),
    Case(2232,2180,"English","Swahili","Each child received one orange and two pears. The youngest child was given an extra apple.","hymt3"),
    Case(2233,2197,"English","Romanian","The engineer disconnected the motor before replacing a damaged cable. She reconnected the motor only after the safety inspection.","hymt3"),
)
