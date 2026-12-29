"""Independent source-only non-English direction holdouts."""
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
 Case(1701,261,'German','Spanish','Die Ärztin hat Herrn König gestern nicht untersucht, sondern nur mit ihm telefoniert. Er soll am Freitag um elf Uhr in die Praxis kommen.','de-es'),
 Case(1702,262,'German','Spanish','Beide Fenster waren geschlossen, als der Regen begann. Trotzdem waren die Bücher auf dem unteren Regal nass geworden.','de-es'),
 Case(1703,263,'German','Italian','Da die Brücke gesperrt war, fuhr Klara mit ihrem Vater über den Fluss. Das Boot gehörte ihrer Nachbarin, nicht ihrer Schwester.','multilingual'),
 Case(1704,264,'Japanese','French','森さんは明日の会議に出席できません。代わりに妹が書類を持って来る予定です。','ja-fr'),
 Case(1705,265,'Japanese','French','二つの箱のうち、軽い方だけを二階へ運んでください。重い方は入口に置いておいてください。','ja-fr'),
 Case(1706,266,'Japanese','Spanish','図書館は月曜日には開きません。予約した本は火曜日の午後に受け取れます。','multilingual'),
 Case(1707,267,'Mandarin Chinese','German','张经理昨天没有批准这份预算。他只要求会计在周三以前把数字重新核对一遍。','zh-de'),
 Case(1708,268,'Mandarin Chinese','German','妹妹把湿衣服挂在阳台上，却把干衣服放进了左边的抽屉。她没有打开右边的抽屉。','zh-de'),
 Case(1709,269,'Mandarin Chinese','French','如果今晚雪停了，明早六点出门。如果雪还在下，就先给司机打电话，不要独自上山。','multilingual'),
)
