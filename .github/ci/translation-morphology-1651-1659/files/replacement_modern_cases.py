"""Fresh varied source-only passages for actual installed grammar evidence; rubric held separately."""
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
 Case(1651,121,'German','English','Schalten Sie die Pumpe erst wieder ein, wenn Frau Neumann den roten Hebel geprüft hat. Lassen Sie das Ventil bis dahin geschlossen.','de-en'),
 Case(1652,122,'German','English','Nach dem Abschied setzte sich der alte Mann ans Fenster. Er hoffte nicht auf eine Antwort, sondern wollte sich an das Lachen seiner Tochter erinnern.','de-en'),
 Case(1653,123,'German','English','Der Zug fährt um Viertel vor sieben ab, nicht um sieben Uhr fünfzehn. Am Dienstag müssen alle Reisenden ihren Ausweis und die ausgedruckte Fahrkarte mitbringen.','de-en'),
 Case(1654,124,'Norwegian (Bokmål)','English','Ikke legg de gule konvoluttene i den øverste skuffen. Kari ba oss ta dem med til kontoret onsdag, før møtet begynner klokken halv to.','no-en'),
 Case(1655,125,'Norwegian (Bokmål)','English','Selv om Per var sliten etter reisen, lovet han å hjelpe søsteren med å male gjerdet. Han kjøpte to spann maling, men glemte penslene.','no-en'),
 Case(1656,126,'Norwegian (Bokmål)','English','Arbeiderne skal ikke bruke den nye heisen før inspektøren har godkjent den. Den gamle heisen kan fortsatt brukes, men bare til gods under 200 kilo.','no-en'),
 Case(1657,127,'Ukrainian','English','Марія залишила синю теку на столі бухгалтера, але не підписала договір. Вона повернеться в четвер після обіду, коли директор буде в офісі.','uk-en'),
 Case(1658,128,'Ukrainian','English','Петро надіслав сестрі два листи, але отримав лише одну відповідь. Він не знав, що другий лист потрапив до іншого міста через помилку в адресі.','uk-en'),
 Case(1659,129,'Ukrainian','English','Не відчиняйте двері лабораторії, доки технік не перевірить тиск у резервуарі. Якщо показник перевищує три бари, вимкніть насос і повідомте керівника.','uk-en'),
)
