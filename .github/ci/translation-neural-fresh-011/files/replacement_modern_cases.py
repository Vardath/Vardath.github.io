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
    Case(1971,0,"English","Afrikaans","The gardener left the young olive tree in its pot for another week. He moved the fig tree closer to the wall."),
    Case(1972,0,"Swahili","English","Mgeni hakulipa kwa fedha taslimu; alitumia kadi. Risiti yake inaonyesha kiasi cha shilingi elfu tano."),
    Case(1973,0,"Bengali","English","আজ দোকানটি বিকেল পাঁচটায় বন্ধ হবে। কাল সকাল আটটার আগে কোনো পণ্য ফেরত নেওয়া হবে না।"),
    Case(1974,0,"English","Catalan","The invoice includes six jars of honey, but only four jars were delivered. Please do not charge for the two missing jars."),
    Case(1975,0,"Slovak","English","Počas opravy bude hlavný vchod zatvorený. Návštevníci môžu použiť bočný vchod, ale iba do šiestej večer."),
    Case(1976,0,"Welsh","English","Peidiwch â gadael y bag wrth y drws. Rhowch ef o dan y bwrdd cyn i'r plant gyrraedd."),
    Case(1977,0,"Icelandic","English","Við keyptum ekki nýjan bíl heldur leigðum þann gamla í tvo daga í viðbót."),
    Case(1978,0,"Tagalog","English","Hindi pa umuuwi ang kapatid ni Ana. Iniwan niya ang pagkain sa mesa ngunit inilagay niya ang gatas sa refrigerator."),
    Case(1979,0,"English","Gujarati","The blue cloth is for the windows, not the chairs. Keep the remaining four metres for next month's repairs."),
    Case(1980,0,"Marathi","English","सीमाने काल पाच रोपे आणली, पण त्यांपैकी दोनच लावली. उरलेली तीन रोपे पावसाळा सुरू झाल्यावर लावायची आहेत."),
    Case(1981,0,"Persian","English","کلیسای قدیمی هنوز بازسازی نشده است. بازدیدکنندگان فقط می‌توانند حیاط را ببینند، نه داخل ساختمان را."),
    Case(1982,0,"Malay","English","Kami tidak menempah bilik yang menghadap laut. Kami memilih dua bilik kecil di tingkat paling atas."),
    Case(1983,0,"English","Khmer","The bus fare does not include the ferry ticket. Keep both tickets until you arrive at the island."),
    Case(1984,0,"Urdu","English","مریم نے ابھی تک چابی نہیں ڈھونڈی۔ اس نے صرف پرانا تالا ہٹایا ہے اور نیا تالا کل لگائے گی۔"),
    Case(1985,0,"English","Amharic","The yellow bicycle belongs to the older brother. His sister repaired its front wheel, not the rear wheel."),
    Case(1986,0,"Serbian","English","Нисмо заборавили његово име, већ смо одлучили да га не помињемо пред децом. Разговор ћемо наставити сутра ујутру."),
)
