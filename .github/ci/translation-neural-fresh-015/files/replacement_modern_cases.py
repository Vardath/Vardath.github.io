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
    Case(2056,1932,"Indonesian","English","Kakaknya menyimpan kuitansi di dalam laci. Adiknya boleh mengambilnya setelah pembayaran terakhir diterima."),
    Case(2057,1933,"Korean","English","동생은 우산을 역에 두고 왔다. 내일 아침에 다시 찾으러 갈 예정이다."),
    Case(2058,1934,"German","French","Beim Antrag muss der Personalausweis im Original vorgelegt werden. Eine Kopie des Reisepasses reicht dafür nicht aus."),
    Case(2059,1935,"English","German","Mira borrowed a heavy blanket from the caretaker. She must return it to the storage room before the caretaker goes home."),
    Case(2060,1993,"English","Romanian","Do not replace the whole tap if the rubber washer is worn. First shut off the water, then fit a new washer."),
    Case(2061,1987,"English","Japanese","The female guide noticed a dent in the metal flask. She did not puncture it, and it was still holding water."),
    Case(2062,1988,"Finnish","English","Naapuri on luvannut hakea laatikon varastosta. Hän ehtii tuoda sen meille vasta perjantaina."),
    Case(2063,1990,"Turkish","English","Kardeşim dün pazardan üç kavanoz bal aldı. İkisini yarın bana getirecek, birini kendisi için saklayacak."),
    Case(2064,1977,"Icelandic","English","Við skilum ekki bókunum í dag. Við fengum leyfi til að hafa þær í þrjár vikur í viðbót."),
    Case(2065,1978,"Tagalog","English","Hindi pa natatanggap ng kapatid ni Rosa ang susi. Tatawag siya sa may-ari pagkatapos ng tanghalian."),
    Case(2066,1980,"Marathi","English","किरणने बाजारातून सहा आंबे आणले. त्यांपैकी चार आंबे किरणने शेजाऱ्यांना दिले."),
    Case(2067,0,"English","Kazakh","The left drawer contains the unused labels. The signed forms are in the right drawer and must not be removed.","multilingual"),
)
