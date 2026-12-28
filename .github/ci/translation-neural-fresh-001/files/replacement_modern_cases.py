"""New held-out source-only modern translation tasks."""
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
    Case(1801,0,'French','English',"Léa devait apporter trois dossiers au bureau avant midi, mais elle n'en a remis que deux. Le troisième est encore dans le tiroir de son père."),
    Case(1802,0,'English','French',"The gardener watered the seedlings before sunrise, but left the new trees untouched because their roots were already wet. She will inspect them again next Thursday."),
    Case(1803,0,'Spanish','English',"Aunque el ascensor funcionaba, los bomberos eligieron la escalera. Nadie debía volver al edificio hasta que la inspectora confirmara que era seguro."),
    Case(1804,0,'English','Spanish',"The clerk refunded 18 dollars for the damaged cup, not the 45 dollars paid for the three plates. Keep the original receipt until the refund arrives."),
    Case(1805,0,'German','English',"Obwohl Clara das Fenster geöffnet hatte, blieb die Luft im Zimmer stickig. Erst nachdem sie auch die Tür geöffnet hatte, wurde es angenehmer."),
    Case(1806,0,'English','German',"Please copy the signed agreement only, not the handwritten notes on your desk. The original document must remain in the locked cabinet until Friday."),
    Case(1807,0,'Japanese','English',"昨日、姉は駅で母を待ちましたが、母は駅ではなく病院に行きました。二人は夕方になってから家で会いました。"),
    Case(1808,0,'Mandarin Chinese','English',"林老师把五本书放在书桌上，却只让学生借走其中两本。剩下的三本是下周考试要用的参考资料。"),
    Case(1809,0,'Arabic','English',"أرسلت مريم الرسالة إلى مدير المدرسة لا إلى المعلمة. طلبت تأجيل الاجتماع إلى يوم الأحد لأن ابنها كان مريضًا ولم يستطع السفر."),
    Case(1810,0,'Russian','English',"Виктор обещал встретить сестру на вокзале в семь утра, но поезд задержался на сорок минут. Он не ушёл домой, а остался ждать."),
    Case(1811,0,'Portuguese','English',"A enfermeira explicou que o remédio devia ser tomado depois do almoço, e não antes. O paciente anotou a instrução e guardou o frasco no armário."),
    Case(1812,0,'English','Italian',"The museum will lend two paintings to the library, provided both are returned before the end of March. The third painting is too fragile to move."),
)
