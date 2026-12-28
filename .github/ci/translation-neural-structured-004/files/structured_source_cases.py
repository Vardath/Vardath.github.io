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
    Case(1965,1901,'stationery.csv','Spanish','English','hymt3','Translate only the description column of the attached CSV into English, preserving all other columns and CSV structure',
        'sku,description,quantity\nF14,"Tres cuadernos verdes, uno sin cubierta",3\nH09,"Botella de vidrio vacía",2\n'),
    Case(1966,1902,'pump.json','French','English','hymt3','Translate the attached file preserving its format into English',
        '{"warnings":["Fermez la vanne avant de retirer le tuyau.","Ne redémarrez pas la pompe avant le signal."],"quantity":7,"active":false}\n'),
    Case(1967,1903,'garden.md','Portuguese','English','hymt3','Translate the attached file preserving its format into English',
        '# Cuidados com os vasos\n\n- Regue as mudas de manhã, não à noite.\n- Deixe a tampa aberta durante dez minutos.\n\n[Ver instruções](https://example.org/gardening)\n'),
)
