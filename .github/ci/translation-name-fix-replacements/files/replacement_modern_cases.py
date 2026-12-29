from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
CASES=(
    Case(1147, 6, "German", "English", "Die Ärztin legte die beiden ungeöffneten Kartons neben die Tür. Wenn der Hausmeister vor acht Uhr kommt, soll er nur den kleineren mitnehmen."),
    Case(1148, 12, "Arabic", "English", "أخبرت سلمى أخاها أن المكتبة ستغلق قبل غروب الشمس بساعة. عليه إعادة الكتاب غدًا، لا اليوم."),
    Case(1149, 13, "Hebrew", "English", "דנה ביקשה מיוסף להניח את המעטפה הסגורה על השולחן ליד החלון. אסור לפתוח אותה עד יום חמישי."),
    Case(1150, 14, "Chinese", "English", "李明医生把两份报告交给王女士。她必须在周五下午三点之前把其中一份送到医院，另一份自己保留。"),
    Case(1154, 8, "Portuguese", "English", "Às nove da manhã, João entregou três envelopes à diretora. Ela guardou apenas o que tinha o selo vermelho e devolveu os outros dois."),
    Case(1155, 9, "Dutch", "English", "Hoewel de noordelijke ingang gisteren gesloten was, mag Pieter vandaag via die ingang naar binnen. Hij moet de sleutel vóór vijf uur terugbrengen."),
    Case(1156, 1, "English", "French", "Before serving the soup, ask Sophie to put the three clean bowls on the lower shelf. Leave the cracked plate on the counter; it must not be used."),
)
