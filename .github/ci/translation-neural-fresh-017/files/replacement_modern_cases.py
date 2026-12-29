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
    Case(2087,1972,"Swahili","English","Mgeni aliwasili kabla ya mvua kuanza. Aliweka begi lake karibu na mlango, kisha akaomba kikombe cha chai."),
    Case(2088,1974,"Catalan","English","La clienta va pagar la factura, però va deixar dos pots buits al taulell. Els recollirà demà."),
    Case(2089,2012,"Armenian","English","Արամը իր հարևանին տվեց հեծանիվը ժամանակավորապես։ Հարևանը խոստացավ վերադարձնել այն ուրբաթ օրը։"),
    Case(2090,2013,"Georgian","English","მუშაკი სახელოსნოში დარჩა მანამდე, სანამ მენეჯერი დაბრუნდა. შემდეგ მან კარი დაკეტა."),
    Case(2091,2014,"Latvian","English","Izstāde paliks atvērta līdz svētdienai. Skolēni var apskatīt gleznas bez maksas."),
    Case(2092,2015,"Lithuanian","English","Kepėjas iškepė keturis kvietinės duonos kepalus. Du jis atidėjo rytojaus užsakymui."),
    Case(2093,2002,"English","Indonesian","The female plumber noticed that the tap was leaking. She replaced the seal without removing the pipe."),
    Case(2094,2003,"English","Malay","The guide led the visitors through the garden. Nobody was allowed to enter the greenhouse without the guide."),
    Case(2095,2020,"Hindi","English","दुकानदार ने कहा कि पार्सल दोपहर तक दुकान में रहेगा। उसके बाद उसे वापस गोदाम भेज दिया जाएगा।"),
    Case(2096,2023,"Turkish","English","Deniz komşusuna üç elma verdi. Komşusu bunlardan birini sakladı, ikisini çocuklara dağıttı."),
    Case(2097,2025,"Italian","English","La sua collega è arrivata in anticipo. Ha preparato la sala prima che il direttore entrasse."),
    Case(2098,2000,"Hebrew","English","הספרן החזיר את שני הספרים למדף, אבל השאיר את המחברת על השולחן. אסור לקחת אותה עד מחר."),
    Case(2099,1996,"Japanese","English","赤い箱だけを倉庫に運んでください。青い箱は作業員が戻るまでここに置いてください。"),
    Case(2100,1997,"Danish","English","Biblioteket åbner først klokken ni på lørdage. De bøger, vi låner i dag, skal afleveres næste fredag."),
    Case(2101,2017,"English","Basque","The gardener placed the small ladder beside the back door to let the painter reach the window. Nobody moved it until evening."),
    Case(2102,2018,"French","Albanian","Envoyez les deux formulaires signés à Lira plutôt qu'au comptable. Elle en gardera une copie avant de les transmettre."),
)
