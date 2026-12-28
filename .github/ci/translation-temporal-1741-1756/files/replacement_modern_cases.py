"""Fresh source-only holdouts for time, abbreviation, and cross-language fidelity."""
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
 Case(1741,121,'German','English','Die Technikerin darf den Aufzug erst benutzen, wenn der Hausmeister die neue Sicherung eingebaut hat. Bis dahin muss sie die Treppe nehmen.','de-en'),
 Case(1742,123,'German','English','Am Donnerstag öffnet die Werkstatt um halb zehn, nicht erst um zehn Uhr zwanzig. Die Ersatzteile liegen schon am Eingang bereit.','de-en'),
 Case(1743,151,'English','French','The museum did not accept the damaged frame. Instead, Gabrielle borrowed a larger one and agreed to bring it back on Tuesday morning.','en-fr'),
 Case(1744,130,'English','German','Prof. Keller spoke with Dr. Stein before the lecture. The two researchers agreed to meet again in the east wing at three o’clock.','en-de'),
 Case(1745,131,'English','French','Although the trail was steep, the hikers reached the shelter before dark. They had left their heavy bags at the village rather than carrying them uphill.','en-fr'),
 Case(1746,141,'Japanese','English','気温が三十度以上になったら、東側の窓を開けてください。西側の窓は閉めたままにしてください。','ja-en'),
 Case(1747,142,'Japanese','English','昨日は荷物が一つも届きませんでしたが、今朝は玄関に三つ置いてありました。すべて京都から送られたものです。','ja-en'),
 Case(1748,143,'Japanese','French','森さんは出発日を火曜日から水曜日に変更したのではありません。火曜日の出発時刻を午前九時から十時に変えただけです。','ja-fr'),
 Case(1749,267,'Mandarin Chinese','German','周护士没有把药交给门口的男子，而是亲自送到了王女士的病房。王女士的妹妹已经在那里等候。','zh-de'),
 Case(1750,268,'Mandarin Chinese','German','把干净的毛巾叠好后放进左边的抽屉。湿毛巾要挂在窗边，不要和干毛巾放在一起。','zh-de'),
 Case(1751,269,'Mandarin Chinese','French','如果明天下午雨停了，我们就沿着小路走到山顶。如果还在下雨，请先联系向导，千万不要独自进山。','multilingual'),
 Case(1752,159,'Norwegian','English','På fredag begynner kurset klokka halv elleve, ikke klokka elleve. Deltakerne må hente adgangskortene før de går inn i salen.','no-en'),
 Case(1753,127,'Ukrainian','English','Марія забула рукавички у лівій кишені куртки, але парасолю взяла з собою. Вона повернеться у вівторок уранці, коли крамниця відчиниться.','uk-en'),
 Case(1754,148,'Ukrainian','English','Механік відремонтував велосипед, але не замінив пошкоджене колесо. Власник заплатив за ремонт і попросив повернути старий ланцюг.','uk-en'),
 Case(1755,158,'Japanese','French','棚の上段のかごは空ですが、下段の箱には五つのリンゴが入っています。リンゴを三つだけ取ってください。','ja-fr'),
 Case(1756,156,'Japanese','English','報告書はまだ提出していません。送信する前に、最初の三つの表だけ確認してください。','ja-en'),
)
