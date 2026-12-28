"""Varied source-only holdouts; expected facts kept outside native prompts."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str='hymt3'
CASES=(
    Case(1916,0,'French','English',"La vieille femme n'avait pas oublié son nom. Elle avait cessé de le prononcer pour ne pas réveiller les souvenirs de son fils."),
    Case(1917,0,'Spanish','English',"Aunque la muestra A se calentó más deprisa, la muestra B conservó el calor durante más tiempo. Ninguna de las dos llegó a hervir."),
    Case(1918,0,'German','English',"Der Antrag gilt erst als eingereicht, wenn die Behörde den Eingang bestätigt hat. Eine Kopie des Entwurfs genügt nicht."),
    Case(1919,0,'English','French',"The cabin was barely visible through the fog. Nobody had lived there since the bridge collapsed, yet somebody had lit a lamp."),
    Case(1920,0,'Portuguese','English',"A médica não descartou a hipótese de uma alergia, mas também não afirmou que essa era a causa. Pediu novos exames."),
    Case(1921,0,'Dutch','English',"De reservegenerator mag alleen worden ingeschakeld als beide hoofdschakelaars uit staan. Controleer eerst of de lampjes gedoofd zijn."),
    Case(1922,0,'Italian','English',"Nonostante avesse promesso di partire all'alba, Luca rimase fino a mezzogiorno per aiutare la vicina a riparare il tetto."),
    Case(1923,0,'English','Spanish',"If all six sensors agree, save a single reading rather than six copies. If even one disagrees, keep each original reading."),
    Case(1924,0,'Modern Greek','English',"Η γέφυρα θα παραμείνει κλειστή μέχρι να πέσει η στάθμη του ποταμού. Οι πεζοί μπορούν να χρησιμοποιούν το παλιό μονοπάτι."),
    Case(1925,0,'English','Japanese',"The child thought the stars were tiny holes in the sky, but her grandfather never told her she was wrong. He asked what might lie beyond them."),
    Case(1926,0,'Arabic','English',"لم يكن التقرير النهائي جاهزًا عندما وصل المدير. أرسلت ليلى المسودة فقط وطلبت منه ألا ينشرها قبل مراجعتها."),
    Case(1927,0,'Hebrew','English',"דנה לא שכחה להביא את המפתח. היא השאירה אותו בכוונה אצל השכן כדי שיוכל לפתוח את הדלת בזמן שהיא בעבודה."),
)
