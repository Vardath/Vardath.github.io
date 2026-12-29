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
    Case(2234,2189,"Marathi","English","मी काल दोन नवीन वह्या विकत घेतल्या. त्यांपैकी एक माझ्या भावाला दिली आणि दुसरी स्वतःसाठी ठेवली.","multilingual"),
    Case(2235,2190,"English","Kazakh","The clerk handed the applicant a paper form. Keep the signed form inside the bottom drawer until Monday.","multilingual"),
    Case(2236,2191,"English","Spanish","After the bus stopped, the woman walked uphill to the station. Her son stayed at the bus stop with the heavy suitcase.","hymt3"),
    Case(2237,2192,"English","French","The doctor's appointment ended ten minutes after noon. I knocked on the office door only after the patient had left.","hymt3"),
    Case(2238,2181,"English","Khmer","Breakfast is not included in the room price. Keep the payment receipt until you leave the hotel.","multilingual"),
    Case(2239,2183,"English","Amharic","The younger brother repaired his older sister's green bicycle. He replaced the rear wheel but did not replace the front wheel.","multilingual"),
    Case(2243,2193,"English","Amharic","Hang the two damp shirts beside the window to dry. Bring the clean dry trousers to the bedroom.","multilingual"),
    Case(2244,2194,"English","Catalan","The pupils may borrow a ruler from the library without paying. A fee applies only if the ruler is damaged.","multilingual"),
    Case(2245,2195,"English","Cebuano","The woman repaired the two sails before lunch. She hung the larger sail beside the house to dry and took the smaller sail onto the boat.","multilingual"),
    Case(2246,2196,"English","Croatian","The vendor weighed two bags of peaches without the metal tray. The woman beside the door had already paid for the cherries.","multilingual"),
    Case(2249,2198,"English","Hindi","Loosen the bottle cap after the water has cooled. Wipe the outside of the bottle with a clean dry cloth.","hymt3"),
    Case(2250,2199,"English","Vietnamese","The senior librarian gave the apprentice three journals to catalogue. The assistant returned them to the library on Friday.","hymt3"),
    Case(2251,2200,"Finnish","English","Asiakas jätti sateenvarjon eteiseen. Hän ehtii hakea sen vasta lauantaina.","hymt3"),
    Case(2252,2201,"Turkish","English","Kardeşim üç defter aldı. İkisini bana verecek, birini kendisi için saklayacak.","hymt3"),
    Case(2253,2203,"Tagalog","English","Hiniram ng kapatid ni Liza ang dalawang aklat kahapon. Ibabalik niya ang mga ito sa aklatan sa Lunes.","hymt3"),
    Case(2254,2204,"English","Malay","The museum guide showed three children the old copper bowls. The children were not allowed to remove the bowls from the shelf.","hymt3"),
    Case(2255,2205,"Turkish","English","Ekin komşusuna üç kavanoz reçel verdi. Komşusu ikisini açtı, birini gelecek hafta için sakladı.","hymt3"),
    Case(2256,2206,"Italian","English","Sua cugina è tornata prima di sera. Ha lasciato l'ombrello nell'ingresso.","hymt3"),
    Case(2257,2208,"English","Afrikaans","The younger sister lent her older brother one woollen scarf. He returned it on Monday after washing it.","hymt3"),
    Case(2258,2209,"English","Belarusian","The western entrance is closed to trucks. Cyclists may use the narrow path on the eastern side.","hymt3"),
    Case(2259,2210,"English","Esperanto","Keep the approved floor plan in the red folder. Put the earlier drawing on the shelf until Friday.","multilingual"),
    Case(2260,2211,"Armenian","English","Արամը երկու մատիտ տվեց իր ընկերոջը։ Ընկերը խոստացավ մեկը վերադարձնել վաղը։","hymt3"),
    Case(2261,2212,"Danish","English","Butikken åbner først klokken ni om mandagen. Varerne skal hentes inden torsdag.","hymt3"),
    Case(2262,2213,"English","Basque","The carpenter placed a long bench beneath the oak tree so the children could sit in the shade. The bench remained there until sunset.","hymt3"),
)
