"""Fresh source-only structured format cases."""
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
    def source(self):return self.text.encode('utf8')
CASES=(
    Case(2084,1965,'supplies.csv','Spanish','English','hymt3','Translate only the description column of the attached CSV into English, preserving all other columns and CSV structure',
        'sku,description,quantity\nP17,"Cuatro lápices azules, dos sin punta",4\nB05,"Caja pequeña de madera cerrada",1\n'),
    Case(2085,1966,'valve.json','French','English','hymt3','Translate the attached file preserving its format into English',
        '{"warnings":["Ouvrez le couvercle après avoir coupé le courant.","Ne touchez pas les câbles avant le départ du technicien."],"quantity":5,"active":true}\n'),
    Case(2086,1967,'orchard.md','Portuguese','English','hymt3','Translate the attached file preserving its format into English',
        '# Instruções para a colheita\n\n- Colha as maçãs maduras, não as verdes.\n- Mantenha a porta fechada durante quinze minutos.\n\n[Consultar o manual](https://example.org/orchard)\n'),
)
