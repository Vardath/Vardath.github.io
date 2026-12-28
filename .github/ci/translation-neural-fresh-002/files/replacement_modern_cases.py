"""Fresh held-out source-only modern translation cases."""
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
    Case(1813,1802,'English','French',"The librarian found the missing atlas beneath an empty box. She returned it to the owner the following morning, not that evening."),
    Case(1814,1804,'English','Spanish',"The potter packed four clay bowls and two glass pitchers in separate cartons. The bowls arrived intact, but one pitcher had cracked."),
    Case(1815,1807,'Japanese','English',"先週、弟は祖母に手紙を書きました。祖母はまだ返事を送っていませんが、明日電話する予定です。"),
    Case(1816,1808,'Mandarin Chinese','English',"陈女士今天买了两张星期五的火车票，但会议改到下周一，她得把车票退掉。"),
    Case(1817,0,'French','English',"Le frère de Marc a emprunté son vélo, mais il le lui rendra avant le dîner. Marc n'a pas besoin de prendre le bus."),
    Case(1818,0,'Spanish','French',"La médica recomendó descansar durante tres días y no levantar objetos pesados hasta el lunes siguiente."),
    Case(1819,0,'German','English',"Die Eintrittskarten für Samstag gelten auch am Sonntag, sofern sie noch nicht benutzt wurden. Kinder unter sechs Jahren brauchen keine Karte."),
    Case(1820,0,'Portuguese','Spanish',"Embora a ponte tenha sido reparada, os caminhões ainda não podem atravessá-la. A restrição termina na próxima terça-feira."),
    Case(1821,0,'English','Italian',"The baker set aside six rolls for the guests, then froze the remaining dough. None of the rolls contained nuts."),
    Case(1822,0,'Russian','English',"Ольга попросила соседа полить цветы только в случае, если до пятницы не будет дождя."),
    Case(1823,0,'Arabic','English',"لم تشتر سلمى الحذاء الأزرق لأنه كان ضيقًا، بل اختارت الحذاء الأسود الذي كان أرخص بعشرة دولارات."),
    Case(1824,0,'English','German',"The driver must wait outside the warehouse until the supervisor signs both forms. Do not leave the keys inside the vehicle."),
    Case(1825,0,'Korean','English',"미나는 어제 동생에게 책 두 권을 빌려 주었지만, 사전은 빌려 주지 않았어요. 동생은 다음 주에 책을 돌려줄 거예요."),
    Case(1826,0,'Turkish','English',"Ayşe, yağmur başladığında pencereleri kapattı fakat balkondaki çiçekleri içeri almadı."),
    Case(1827,0,'Dutch','English',"De monteur verving alleen de kapotte lamp, hoewel de eigenaar ook om een nieuwe schakelaar had gevraagd."),
    Case(1828,0,'Vietnamese','English',"Lan đã gửi ba bức ảnh cho chị gái vào sáng nay, nhưng chưa gửi đoạn phim vì tệp quá lớn."),
)
