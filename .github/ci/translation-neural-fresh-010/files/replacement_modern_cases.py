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
    Case(1932,1889,"Indonesian","English","Rina menitipkan kunci kepada adiknya sebelum berangkat. Adiknya belum tahu kapan Rina akan pulang."),
    Case(1933,1890,"Korean","English","수진은 동생에게 우산을 빌려주었다. 동생은 비가 그치면 우산을 돌려주기로 했다."),
    Case(1934,1893,"German","French","Für die Abholung reicht ein Personalausweis. Für die Reise ins Ausland muss jedoch der Reisepass mitgenommen werden."),
    Case(1935,1894,"English","German","Tim borrowed a ladder yesterday. He has to bring it back before the workshop closes tomorrow."),
    Case(1936,1905,"Romanian","English","Nu deschideți a doua cutie până nu verificați sigiliul primei cutii. Păstrați ambele etichete."),
    Case(1937,1915,"Russian","English","Олег оставил записку у входа, чтобы сестра не забыла о встрече. Он не просил её звонить после полуночи."),
    Case(1938,1919,"English","French","The old log cabin stood beside the lake. It had been empty for years, but its chimney was still intact."),
    Case(1939,1921,"Dutch","English","Zet de machine pas aan als de waarschuwingslichten gedoofd zijn. De groene lamp moet blijven branden."),
    Case(1940,1926,"Arabic","English","لم تكتمل المراجعة حين وصلت ندى. أرسل سامي النسخة الأولى فقط وطلب منها الانتظار حتى الصباح."),
    Case(1941,1910,"Turkish","English","Deniz kitabı komşusuna bıraktı, ancak onu okumasını istemedi. Pazar günü geri alacak."),
    Case(1942,1911,"English","Arabic","The parcel weighs exactly two kilograms with its cardboard box. Do not count the weight of the packaging twice."),
    Case(1943,1922,"Italian","English","Marco aveva promesso di partire prima di pranzo, ma rimase fino a sera per aiutare la sua vicina a ritrovare il cane."),
    Case(1944,1923,"English","Spanish","Combine the five readings only if every sensor reports the same value. If one sensor differs, save all five readings separately."),
    Case(1945,1916,"French","English","Le visiteur n'avait pas oublié le nom de la personne rencontrée à l'aube. Il avait choisi de ne plus le prononcer en public."),
    Case(1946,0,"Japanese","English","午後二時までに赤い箱だけを倉庫に運んでください。青い箱は明日の検査が終わるまでここに置いてください。"),
    Case(1947,0,"Mandarin Chinese","English","陈医生没有说病人已经康复，只说体温比昨天低了两度。必须等到下午才能出院。"),
    Case(1948,0,"English","Korean","The museum ticket includes the temporary exhibition but not the guided tour. Children under twelve enter the garden for free."),
    Case(1949,0,"English","Vietnamese","Mai paid for the repairs, not the replacement motor. The shop agreed to return the remaining money next Friday."),
    Case(1950,0,"Spanish","Portuguese","El tren no salió a tiempo debido a una avería. Los viajeros del último vagón fueron trasladados a otro tren, sin pagar un segundo billete."),
    Case(1951,0,"English","Polish","Do not close the balcony door while the paint is drying. Leave the bedroom window open until sunset."),
    Case(1952,0,"Ukrainian","English","Марія принесла дві чашки кави, але жодної не випила. Вона залишила їх на столі для гостей."),
    Case(1953,0,"Swedish","English","Stäng inte av kylskåpet förrän maten har flyttats till det andra rummet. Skriv ner temperaturen innan du går."),
    Case(1954,0,"Danish","English","Biblioteket åbner først klokken ti om lørdagen. Bøger, der afleveres i dag, bliver ikke registreret før mandag."),
    Case(1955,0,"English","Czech","The gardener planted four pear trees at the northern end of the yard. Two apple trees were already growing beside the eastern fence."),
    Case(1956,0,"Finnish","English","Emme tilanneet uutta konetta, vaan korjasimme vanhan. Varaosat saapuvat vasta ensi keskiviikkona."),
    Case(1957,0,"English","Hungarian","Sarah has not yet received the final invoice. She has already paid the deposit and will pay the balance after the inspection."),
    Case(1958,0,"Thai","English","อย่าเปิดหน้าต่างด้านทิศตะวันตกจนกว่าฝนจะหยุด ส่วนประตูด้านทิศเหนือให้เปิดไว้ได้"),
    Case(1959,0,"English","Hebrew","The older sister kept the last photograph in a wooden box. Her younger brother had never seen it before."),
    Case(1960,0,"Hindi","English","रवि ने कल तीन किताबें लौटाईं, लेकिन शब्दकोश अभी भी उसके पास है। उसे वह सोमवार तक वापस करना है।"),
    Case(1961,0,"English","Indonesian","The shopkeeper gave the young customer a receipt, not a discount. The customer had already paid the full price."),
    Case(1962,0,"Norwegian","English","Selv om strømmen kom tilbake før midnatt, startet ikke pumpen før klokken seks om morgenen. Ventilen var fremdeles stengt."),
    Case(1963,0,"English","Turkish","The boat can carry eight passengers instead of ten when the river is shallow. Bags must remain on the floor, not on the seats."),
)
