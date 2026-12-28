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
    Case(1901,1869,'warehouse.csv','Spanish','English','hymt3','Translate only the description column of the attached CSV into English, preserving all other columns and CSV structure',
        'sku,description,quantity\nC08,"Linterna azul sin pilas",4\nD12,"Cuatro vasos pequeños, dos agrietados",10\n'),
    Case(1902,1870,'safety.json','French','English','hymt3','Translate the attached file preserving its format into English',
        '{"warnings":["Débranchez la prise seulement après l’arrêt du moteur.","Ne touchez pas au fil noir."],"quantity":5,"active":false}\n'),
    Case(1903,1871,'plants.md','Portuguese','English','hymt3','Translate the attached file preserving its format into English',
        '# Cuidados com as mudas\n\n- Pulverize as folhas apenas ao anoitecer.\n- Não enterre as raízes demasiado fundo.\n\n[Mais informações](https://example.org/plants)\n'),
)
