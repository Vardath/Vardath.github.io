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
    Case(2271,2223,"Swahili","English","Mkulima alileta vikapu vitatu vya maembe sokoni. Aliuza viwili asubuhi na akabakiza kimoja kwa familia yake.","multilingual"),
    Case(2272,2224,"English","Georgian","The library is closed on Tuesday but opens on Wednesday at nine in the morning. Return the blue book before Friday.","multilingual"),
    Case(2273,2225,"English","Lithuanian","The baker carried a basket of fresh rolls to the school. The carpenter brought two wooden benches later that afternoon.","hymt3"),
    Case(2274,2226,"English","Indonesian","The plumber repaired a leaking pipe in the kitchen, while the electrician replaced a broken switch in the hallway.","hymt3"),
    Case(2275,2231,"English","Burmese","The fisherman put three baskets beside the boat and dried the fishing nets on the beach before sunset.","hymt3"),
    Case(2276,2232,"English","Swahili","The youngest child received one orange, and the oldest child received two mangoes. They shared the fruit after school.","multilingual"),
    Case(2277,2233,"English","Romanian","The female doctor examined the little boy before his grandmother took him home. His uncle waited outside.","hymt3"),
)
