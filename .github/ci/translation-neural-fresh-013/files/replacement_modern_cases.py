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
    Case(1996,1946,"Japanese","English","白い封筒だけを受付に届けてください。黄色い封筒は担当者が戻るまで金庫に入れておいてください。"),
    Case(1997,1954,"Danish","English","Bussen kører først klokken syv om søndagen. Billetter, der købes i dag, gælder også på mandag."),
    Case(1998,1955,"English","Czech","The carpenter measured two wooden boards and two metal rods. Three shelves were already fixed to the wall."),
    Case(1999,1958,"Thai","English","ให้ปิดไฟในห้องครัวก่อนออกจากบ้าน ส่วนไฟหน้าประตูให้เปิดไว้จนถึงเช้า"),
    Case(2000,1959,"English","Hebrew","The younger sister hid the brass compass in a leather bag. Her older brother had already searched the cupboard twice."),
    Case(2001,1938,"English","French","The slate roof of the stone cottage was damaged by hail. Its oak door remained intact, despite the storm."),
    Case(2002,0,"English","Indonesian","The mechanic borrowed a wrench from the neighbour but returned it before noon. She did not borrow the ladder."),
    Case(2003,0,"English","Malay","The guide took the visitors to the upper gate, not the lower entrance. They rested beside the river for fifteen minutes."),
    Case(2004,0,"German","Romanian","Der Besitzer bot an, den gesprungenen Bildschirm kostenlos zu ersetzen. Die Reparatur des Akkus würde weiterhin dreißig Lei kosten."),
    Case(2005,0,"English","Turkish","Although the guests arrived early, the kitchen was not ready. They were served tea instead of coffee."),
    Case(2006,0,"English","Chinese (Han (Traditional variant))","We can collect the keys on Thursday, but please do not sign the contract until the owner has corrected the address."),
    Case(2007,0,"English","Bengali","The clerk counted seven packages; only four contained glass. The other three remained unopened."),
    Case(2008,0,"English","Swahili","The farmer gave each child one mango, but the two youngest children received an extra banana."),
    Case(2009,0,"English","Nepali","The school will be closed for two days because the bridge is being repaired. Classes resume on Friday."),
    Case(2010,0,"English","Tamil","The doctor asked the patient to take the medicine after dinner, not before breakfast. The instructions were written on the bottle."),
    Case(2011,0,"English","Burmese","The blue boat returned before dark. Its passengers waited at the eastern pier while the captain repaired the engine."),
    Case(2012,0,"English","Armenian","The librarian lent the student two dictionaries. She was asked to return them on the second Monday of next month."),
    Case(2013,0,"English","Georgian","The worker closed the northern valve first. The southern valve must remain open until the pressure drops."),
    Case(2014,0,"Spanish","Latvian","La exposición terminó el domingo, pero el museo permaneció abierto. Los visitantes todavía podían ver los cuadros de la tercera planta."),
    Case(2015,0,"English","Lithuanian","The baker sold six rye loaves before eight in the morning. Two wheat loaves were kept for the evening meal."),
    Case(2016,0,"English","Estonian","The teacher returned the homework without marking the final question. The pupils were allowed to correct it the following day."),
    Case(2017,0,"English","Basque","The bus driver stopped beside the old bridge to let three passengers out. Nobody boarded there."),
    Case(2018,0,"French","Albanian","Veuillez envoyer le calendrier révisé à Mira, pas au directeur. Elle vérifiera les dates avant de l'imprimer."),
    Case(2019,0,"English","Macedonian","The child put his wet shoes beside the stove, not on it. He returned to collect them after lunch."),
    Case(2020,1960,"Hindi","English","नर्स ने दवा शाम तक रोकने को कहा। यदि दर्द बढ़े तो मरीज को तुरंत अस्पताल जाना चाहिए।"),
    Case(2021,1962,"Norwegian","English","Selv etter at biblioteket stengte, ventet Ingrid utenfor til vennen kom. Hun leverte ikke nøkkelen før neste morgen."),
    Case(2022,1963,"English","Turkish","Boxes containing glass must be placed on the lower shelf. Leave the metal containers next to the door until the courier arrives."),
    Case(2023,1941,"Turkish","English","Ece, komşusuna anahtarı verdi fakat evin kapısını açmasını istemedi. Anahtarı cuma günü geri alacak."),
    Case(2024,1942,"English","Arabic","The package weighs exactly three kilograms including the wooden crate. Do not add the crate's weight a second time."),
    Case(2025,1943,"Italian","English","Lucia aiutò la sua collega a chiudere il negozio prima delle nove, ma dimenticò di riportare le chiavi al custode."),
    Case(2026,0,"Polish","English","Marta kupiła trzy bilety, ale tylko dwa były ważne na wieczorny pociąg. Trzeci bilet wymieniła na następny dzień."),
    Case(2027,0,"Bengali","English","রবি খাতা দুটি স্কুলে নিয়ে গেল, কিন্তু নিজের বইটি বাড়িতে রেখে দিল। শিক্ষক তাকে কাল বইটি আনতে বললেন।"),
)

