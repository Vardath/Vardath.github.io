"""Original source-only file-format holdouts, independent of prior fixtures."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    name:str
    source_language:str
    target:str
    pack:str
    request:str
    text:str
    @property
    def source(self): return self.text.encode('utf8')
CASES=(
    Case(1845,0,'inventory.csv','Spanish','English','hymt3','Translate only the description column of the attached CSV into English, preserving all other columns and CSV structure',
         'sku,description,quantity\nT08,"Taza verde sin asa",4\nC12,"Dos cajas pequeñas, una vacía",2\n'),
    Case(1846,0,'instructions.json','French','English','hymt3','Translate the attached file preserving its format into English',
         '{"steps":["Ne touchez pas au câble rouge.","Attendez que le voyant vert s’allume."],"count":2,"enabled":true}\n'),
    Case(1847,0,'dialogue.srt','German','English','hymt3','Translate the attached file preserving its format into English',
         '1\n00:00:00,300 --> 00:00:02,000\nDer Zug fährt erst um acht Uhr ab.\n\n2\n00:00:02,300 --> 00:00:05,500\nWarte am zweiten Eingang, nicht am ersten.\n'),
    Case(1848,0,'guide.md','Portuguese','English','hymt3','Translate the attached file preserving its format into English',
         '# Cuidados com a planta\n\n- Regue somente quando a terra estiver seca.\n- Não deixe a planta ao sol durante a tarde.\n\n[Mais informações](https://example.org/gardening)\n'),
)
