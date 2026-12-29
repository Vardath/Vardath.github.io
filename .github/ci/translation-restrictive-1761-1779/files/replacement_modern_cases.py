"""Fresh source-only translation cases, covering speech acts, roles, and quantities."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str
CASES=(
 Case(1761,125,'Norwegian','English','Marius lovet å følge søsteren til legen på onsdag, selv om han hadde mye arbeid. Han fant bussrutene, men bestilte ikke billettene.','no-en'),
 Case(1762,126,'Norwegian','English','Ingen får bruke den nye heisen før inspektøren har godkjent den. Den gamle heisen er i drift, men bare ansatte med nøkkelkort får bruke den.','no-en'),
 Case(1763,133,'Mandarin Chinese','English','赵医生请我们在周三上午九点之前到医院办理登记。她说，只需带上今年的血液检查结果，不必带去年的病历。','zh-en'),
 Case(1764,134,'Mandarin Chinese','German','何先生把两个包裹交给姐姐，却忘了寄出抽屉里的信。晚上，他才知道姐姐已经坐火车去了上海。','zh-de'),
 Case(1765,136,'Mandarin Chinese','German','郑老师通知我们，星期六的考试推迟了二十五分钟。请务必在下午两点之前到达学校，并携带身份证。','zh-de'),
 Case(1766,262,'German','Spanish','Die Tür zur Werkstatt war fest verschlossen, als der Wind das Dach beschädigte. Trotzdem lagen am nächsten Morgen mehrere zerbrochene Ziegel auf dem Boden neben der Werkbank.','de-es'),
 Case(1767,160,'English','German','The temperature must stay below 40 degrees Celsius while the adhesive hardens. If it reaches 40 degrees or higher, stop the process and inform the supervisor.','en-de'),
 Case(1768,161,'English','Swedish','The committee approved the revised budget, provided that the annual total did not exceed 60,000 kronor. It explicitly rejected the proposal to increase the monthly fee.','en-sv'),
 Case(1769,162,'English','Danish','As dusk descended, the lighthouse was barely visible through the haze. We followed the sound of the bell and kept away from the rocks on the eastern side of the harbour.','en-da'),
 Case(1770,163,'English','Portuguese','This receipt confirms that the deposit of 250 euros has been paid, but it does not confirm payment of the outstanding 750 euros. Please retain both receipts until the balance is settled.','en-pt'),
 Case(1771,164,'English','French','Please check only the four marked pages of the contract. The unsigned appendices remain confidential and must not be forwarded to the other participants.','en-fr'),
 Case(1772,165,'Ukrainian','English','На світанку туман зник, але річка ще була надто глибокою для переправи. Мандрівники вирішили зачекати на човен замість того, щоб іти через воду.','uk-en'),
 Case(1773,264,'Japanese','French','姉は昨日、青いかばんを買いました。妹は同じかばんを買わずに、代わりに赤い財布を選びました。','ja-fr'),
 Case(1774,265,'Japanese','French','廊下にある二つの箱のうち、背の低い箱だけを倉庫に運んでください。背の高い箱は窓のそばに残してください。','ja-fr'),
 Case(1775,144,'Japanese','English','田中さんは朝、玄関の電灯を消しました。しかし、台所の電灯は夜までつけたままにしました。','ja-en'),
 Case(1776,145,'Mandarin Chinese','English','今天上午十点，周老师接到学校的通知。她没有给学生打电话，而是给学生的家长发了一条短信。','zh-en'),
 Case(1777,146,'Mandarin Chinese','German','王女士买了两张星期四的车票，却没有买回程车票。她打算把其中一张送给弟弟。','zh-de'),
 Case(1778,69,'Japanese','French','伊藤さんは財布をバスの中に忘れました。明日は妹がバス会社に電話することになっています。','ja-fr'),
 Case(1779,140,'Japanese','French','山本さんは疲れていたので、自分で車を運転せずに兄に病院まで送ってもらいました。兄はその日の夕方に家に帰りました。','ja-fr'),
)
