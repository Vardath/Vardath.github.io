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
    Case(2157,2087,"Swahili","English","Mwalimu aliingia darasani kabla ya kengele kulia. Aliweka vitabu vyake juu ya meza kisha akafungua dirisha.","hymt3"),
    Case(2158,2090,"Georgian","English","მარიამი მივიდა მაღაზიაში. იქ მან სამი წიგნი იყიდა, შემდეგ სახლში დაბრუნდა.","multilingual"),
    Case(2159,2092,"Lithuanian","English","Pardavėjas atvežė penkis ruginių miltų maišus. Du maišus paliko sandėlyje, o tris pristatė kepyklai.","multilingual"),
    Case(2160,2093,"English","Indonesian","The plumber found a crack in the kitchen pipe. She shut off the water before replacing the damaged joint.","hymt3"),
    Case(2161,2094,"English","Malay","The museum guide led three children into the exhibition hall. The guide asked them not to touch the old coins.","hymt3"),
    Case(2162,2096,"Turkish","English","Ece komşusuna dört portakal getirdi. Komşusu birini yedi, üçünü ertesi güne sakladı.","hymt3"),
    Case(2163,2097,"Italian","English","La sua vicina è tornata tardi. Ha lasciato le chiavi sul tavolo prima di uscire di nuovo.","hymt3"),
    Case(2164,2098,"Hebrew","English","היא הניחה את המפה על המדף ואמרה שאסור להזיז אותה לפני יום שישי.","hymt3"),
    Case(2165,2111,"English","Afrikaans","The younger brother lent his older sister a warm scarf. She returned it on Tuesday, but kept the gloves until Friday.","multilingual"),
    Case(2166,2112,"English","Belarusian","The southern bridge is open to pedestrians but closed to heavy vehicles. The western road is the only route for trucks.","multilingual"),
    Case(2167,2113,"Finnish","English","Aino löysi kaksi vanhaa kirjaa. Hän palautti toisen kirjastoon ja jätti toisen pöydälle.","hymt3"),
    Case(2168,2114,"English","Esperanto","Send the revised floor plan to the northern office. Keep the original drawing in a separate folder.","multilingual"),
    Case(2169,2115,"English","Fijian","The host put bananas and papayas on two plates. The visitors could eat the fruit without paying.","multilingual"),
    Case(2170,2056,"Indonesian","English","Kakaknya membawa tiga kotak ke rumah. Adiknya membuka satu kotak dan menyimpan dua kotak lainnya.","hymt3"),
    Case(2171,2057,"Korean","English","동생은 어제 버스에 가방을 두고 내렸다. 오늘 오후에 가방을 찾으러 갈 예정이다.","hymt3"),
    Case(2172,2058,"German","French","Zeigen Sie bitte Ihren Personalausweis am Schalter. Eine Kopie des Führerscheins wird nicht akzeptiert.","hymt3"),
)
