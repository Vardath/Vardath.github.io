"""Fresh, held-out source-only native translation cases plus one infrastructure replay."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str='hymt3'
CASES=(
    Case(1829,1813,'English','French',"The architect discovered the missing drawing behind the cupboard. She gave it to her colleague the following afternoon, not that morning."),
    Case(1830,1816,'Mandarin Chinese','English',"周小姐原定本周四去医院，但医生把预约改到下周三，所以她今天取消了车票。"),
    Case(1831,1818,'Spanish','French',"La dentista examinó al niño y le recomendó no comer alimentos duros durante dos días."),
    Case(1832,1820,'Portuguese','Spanish',"Embora tenham reparado a estrada principal, o autocarro ainda não pode passar. A circulação normal só recomeça na próxima quinta-feira."),
    Case(1833,1824,'English','German',"The technician must remain in the lobby until the manager unlocks the equipment room. Do not switch on the damaged printer."),
    Case(1834,1821,'English','Italian',"The baker offered the children four crusty bread rolls, then placed the remaining dough in the refrigerator. Neither of the two cakes contained almonds."),
    Case(1835,1825,'Korean','English',"지수는 어제 동생에게 파란 우산을 빌려 주었어요. 동생은 금요일에 우산을 돌려줄 거예요."),
    Case(1836,1828,'Vietnamese','English',"Mai đã đưa cho chị gái hai chìa khóa hôm qua, nhưng chưa đưa chìa khóa thứ ba vì nó bị mất."),
    Case(1817,0,'French','English',"Le frère de Marc a emprunté son vélo, mais il le lui rendra avant le dîner. Marc n'a pas besoin de prendre le bus."),
    Case(1837,0,'English','Japanese',"The spare key is not in the blue envelope. Nao put it in the small wooden box only after her aunt had left."),
    Case(1838,0,'Spanish','Italian',"Aunque la luz del pasillo seguía encendida, nadie entró en la oficina. El guardia encontró dos ventanas abiertas y cerró únicamente la de la izquierda."),
    Case(1839,0,'German','French',"Mara darf den Ausweis ihrer Schwester nicht benutzen. Sollte ihr eigener Ausweis bis Donnerstag nicht ankommen, muss sie den Termin verschieben."),
    Case(1840,0,'Indonesian','English',"Rina sudah membayar separuh biaya perbaikan, tetapi teknisi belum mengganti bagian yang rusak. Ia akan membayar sisanya setelah mesin diuji."),
    Case(1841,0,'Ukrainian','English',"Олена залишила дві коробки біля дверей, а третю віднесла до підвалу. Вона попросила сусіда не відкривати жодної до її повернення."),
    Case(1842,0,'Persian','English',"مینا دیروز دو نامه نوشت، اما فقط یکی را فرستاد. نامهٔ دوم هنوز روی میز خواهرش است."),
    Case(1843,0,'English','Zulu',"The children planted five small trees behind the school. They water the trees every morning unless it has rained overnight.",'multilingual'),
    Case(1844,0,'English','Mongolian',"The north door is locked. Please use the entrance on the east side until the caretaker returns tomorrow.",'multilingual'),
)
