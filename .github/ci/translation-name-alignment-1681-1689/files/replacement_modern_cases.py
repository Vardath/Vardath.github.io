"""Independent source-only holdouts for source grammar name triage and blind unit alignment."""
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
 Case(1681,121,'German','English','Öffnen Sie die Luke erst, nachdem Herr Weber das grüne Licht gesehen hat. Drücken Sie vorher nicht auf den schwarzen Knopf.','de-en'),
 Case(1682,123,'German','English','Der Bus nach Bremen fährt heute um halb acht ab, nicht um acht Uhr fünfzehn. Die Fahrgäste sollen ihre Karten am Eingang vorzeigen.','de-en'),
 Case(1683,147,'German','English','Frau Hoffmann legte die Rechnung in den zweiten Ordner, nicht auf den Tisch. Der Umschlag blieb verschlossen, weil die Unterschrift fehlte.','de-en'),
 Case(1684,127,'Ukrainian','English','Олена поклала старий ключ у праву кишеню пальта, але не замкнула двері. Вона прийде в понеділок уранці, коли сторож буде на місці.','uk-en'),
 Case(1685,148,'Ukrainian','English','Майстер полагодив годинник, але не замінив батарейку. Власниця заплатила за ремонт і попросила повернути стару деталь.','uk-en'),
 Case(1686,149,'Ukrainian','English','Після обіду Богдан приніс дві коробки книжок до школи. Третю коробку він залишив у машині, бо вона була надто важка.','uk-en'),
 Case(1687,150,'English','German','After the storm, Tobias found the old boat behind the warehouse, not beside the pier. He asked the caretaker for a dry rope.','en-de'),
 Case(1688,151,'English','French','The librarian did not lend Charlotte the green atlas. She borrowed a smaller map instead and promised to return it on Wednesday.','en-fr'),
 Case(1689,152,'English','Portuguese','Keep the east window shut until the rain has stopped. If the ceiling begins to drip, move both chairs to the corridor.','en-pt'),
)
