"""Independent source-only holdouts for exact source-unit review and context isolation."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str
CASES=(
 Case(1691,125,'Norwegian','English','Ingrid lovet å hjelpe broren med å reparere sykkelen, selv om hun var sliten etter arbeidet. Hun fant en ny kjede, men manglet riktig verktøy.','no-en'),
 Case(1692,126,'Norwegian','English','Ingen må bruke den østre trappen før ingeniøren har undersøkt rekkverket. Den vestre trappen er åpen, men bare for ansatte som har adgangskort.','no-en'),
 Case(1693,138,'English','Danish','I had hoped the road would reopen before sunset, but it remained closed all night. We reached the hotel only after the driver found a different route.','en-da'),
 Case(1694,133,'Mandarin Chinese','English','陈医生请我们在星期五上午十一点以前把报告交到办公室。她还说，不必再带去年的检查结果。','zh-en'),
 Case(1695,134,'Mandarin Chinese','German','孙先生把三封信交给哥哥，却没有寄出桌上的明信片。第二天，他发现哥哥已经去了北京。','zh-de'),
 Case(1696,136,'Mandarin Chinese','German','刘老师说，星期四的课程推迟了四十分钟。请在上午十点以前到教室，并带上学生证。','zh-de'),
 Case(1697,153,'Norwegian','English','Toget var fullt, så Lars måtte vente på neste avgang. Han sendte datteren en melding, men hun hadde allerede forlatt stasjonen.','no-en'),
 Case(1698,154,'English','Swedish','The neighbour returned both borrowed plates but forgot the glass bowl. Sofia left a note asking him to bring it back before Saturday.','en-sv'),
 Case(1699,155,'English','Danish','Although the garden was dry, Anna did not turn on the sprinkler. She filled a small watering can and carried it to the new seedlings.','en-da'),
)
