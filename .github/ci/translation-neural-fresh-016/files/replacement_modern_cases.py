"""Novel source-only passages covering style, narrative, chronology, instructions, and causality."""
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
    Case(2068,0,"English","Spanish","At first I believed the bell had rung because the meeting was over. Only when I saw smoke coming from the corridor did I realise that it was a fire alarm. I left my coat behind and followed the others downstairs."),
    Case(2069,0,"English","French","The clock on the wall was five minutes slow. The clock on my phone was correct, so I waited outside until the shop opened rather than knocking on the door."),
    Case(2070,0,"English","Arabic","For each kilogram of dry rice, measure two litres of water. If the rice has already been soaked, use less water. Do not add the salt until the water has started boiling."),
    Case(2071,0,"English","Chinese","A week after the storm, the old road was still impassable. The villagers had repaired the footbridge themselves, but the council had not yet inspected it. Until then, no vehicles were allowed across."),
    Case(2072,0,"English","Italian","Although Daniel had never seen the sea before, the sound of the waves seemed strangely familiar. He stood beside his grandmother and tried to imagine the fishing boats she remembered from childhood."),
    Case(2073,0,"English","Ukrainian","The tenant paid the rent on Thursday, but the landlord did not receive the transfer until Monday. Keep the bank receipt as evidence of the date the payment was made."),
    Case(2074,0,"English","Hindi","Before starting the repair, disconnect the device from the electricity supply. Wait ten minutes for it to cool. Never touch the metal casing while it is connected."),
    Case(2075,0,"English","Vietnamese","The letter was intended for the head librarian, not the library assistant. If she is absent, leave it unopened on her desk; do not give it to anyone else."),
    Case(2076,0,"French","English","Il avait beau connaître la route, il se perdit dans le brouillard. Au lieu de continuer, il s'arrêta près d'une ferme et demanda à l'agricultrice de lui indiquer le chemin."),
    Case(2077,0,"Spanish","English","El informe no se entregará hasta que todas las cifras hayan sido revisadas. Si se encuentra algún error, se corregirá antes de enviar la versión definitiva."),
    Case(2078,0,"German","English","Die Ampel sprang gerade auf Rot, als der Fahrer an der Kreuzung ankam. Er bremste rechtzeitig, obwohl die Fahrbahn wegen des Regens rutschig war."),
    Case(2079,0,"Portuguese","English","Por mais que tentasse, Ana não conseguia abrir a janela. Descobriu mais tarde que o trinco estava preso por uma camada de tinta seca."),
    Case(2080,0,"Italian","English","Non avendo ricevuto risposta entro venerdì, Luca decise di telefonare lunedì mattina. Non voleva inviare una seconda lettera senza sapere che fine avesse fatto la prima."),
    Case(2081,0,"Modern Greek","English","Η Ελένη είχε υποσχεθεί να επιστρέψει τα βιβλία πριν κλείσει η βιβλιοθήκη. Όταν όμως έφτασε, διαπίστωσε ότι την είχαν κλείσει νωρίτερα λόγω της βλάβης."),
    Case(2082,0,"Dutch","English","De oude man stond erop dat niemand de boom zou kappen. Hij had hem samen met zijn vader geplant, lang voordat de nieuwe huizen werden gebouwd."),
    Case(2083,0,"Russian","English","Мы собирались встретиться в среду, но из-за забастовки поезда отменили. Поэтому договорились перенести встречу на пятницу, а не на четверг."),
)
