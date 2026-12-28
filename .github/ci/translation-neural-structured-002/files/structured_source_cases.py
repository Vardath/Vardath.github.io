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
    Case(1869,1845,'stock.csv','Spanish','English','hymt3','Translate only the description column of the attached CSV into English, preserving all other columns and CSV structure',
        'sku,description,quantity\nA07,"Botella roja sin tapón",3\nB11,"Tres bolsas grandes, una rota",8\n'),
    Case(1870,1846,'warnings.json','French','English','hymt3','Translate the attached file preserving its format into English',
        '{"warnings":["Ne fermez pas la porte bleue.","Attendez que le moteur s’arrête."],"quantity":2,"active":false}\n'),
    Case(1871,1848,'garden.md','Portuguese','English','hymt3','Translate the attached file preserving its format into English',
        '# Cuidado com as sementes\n\n- Regue apenas de manhã, antes de sair.\n- Não coloque as sementes na água quente.\n\n[Outras instruções](https://example.org/seeds)\n'),
)
