from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
CASES=(
    Case(21, 1, 'English', 'French', 'Noémie put five brass coins in the drawer before cycling to the mill. The baker locked the side entrance, not the main one.'),
    Case(22, 2, 'Italian', 'French', "Ieri Bianca ha portato tre tazze al laboratorio. Il custode non ha acceso la lampada; ha riposto le tazze nell'armadio e ha chiamato Pietro."),
    Case(23, 6, 'German', 'English', 'Vor dem Regen schließt Eva das Gartentor ab. Sie übergibt dem Gärtner die Schaufel, nicht dem Fahrer.'),
    Case(24, 7, 'English', 'German', 'Adjust the flow to 1.75 litres per minute. Keep the temperature below 55 °C. Switch off the pump before removing the filter.'),
    Case(25, 8, 'Portuguese', 'English', 'O irmão de Lúcia colocou os três selos num envelope verde. Na sexta-feira entregará apenas dois à bibliotecária.'),
    Case(26, 9, 'Dutch', 'English', 'De wandelaars verlieten het dorp, maar bereikten de bergtop niet. Zij zullen maandag terugkomen.'),
    Case(27, 10, 'Russian', 'English', 'Ирина одолжила Олегу два зонта, но не дала ему ключ. Утром он вернул оба зонта.'),
    Case(28, 12, 'Arabic', 'English', 'وضعت ليلى خمس رسائل في الصندوق، لكنها لم تغلق النافذة الشمالية. ستعود يوم السبت.'),
    Case(29, 13, 'Hebrew', 'English', 'דוד הניח שלושה תפוחים על הצלחת ולא סגר את החלון. מחר הוא יחזור.'),
    Case(30, 14, 'Mandarin Chinese', 'English', '王芳把四张车票放进信封，却没有寄出去。她星期五会回来。'),
)
