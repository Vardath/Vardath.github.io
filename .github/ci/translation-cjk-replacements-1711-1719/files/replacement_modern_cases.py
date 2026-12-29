"""Independent source-only CJK replacement and new holdouts."""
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
 Case(1711,69,'Japanese','French','高橋さんは昨日、鍵を駅に忘れました。今日は妹が駅員に電話する予定です。','ja-fr'),
 Case(1712,139,'Japanese','English','電車が遅れていたので、佐々木さんは昼食を買わずに会議室へ向かいました。会議は午後二時からです。','ja-en'),
 Case(1713,140,'Japanese','French','中村さんは眠かったので、運転せずに兄に空港まで送ってもらいました。兄はその後すぐ家に戻りました。','ja-fr'),
 Case(1714,144,'Japanese','English','青木さんは窓を開けませんでした。代わりに、部屋の奥の扇風機をつけました。','ja-en'),
 Case(1715,145,'Mandarin Chinese','English','今天早上八点，陈老师收到停课通知。她没有去学校，而是给家长发了一封邮件。','zh-en'),
 Case(1716,146,'Mandarin Chinese','German','李女士昨天买了三本词典，但没有买地图。她打算周五把其中一本送给弟弟。','zh-de'),
 Case(1717,156,'Japanese','English','この資料はまだ完成していません。印刷する前に、最後の二ページだけ確認してください。','ja-en'),
 Case(1718,157,'Mandarin Chinese','English','如果你找不到钥匙，请先问前台。不要把备用钥匙留在门外。','zh-en'),
 Case(1719,158,'Japanese','French','冷蔵庫の上の箱は空ですが、下の引き出しには四つの卵が入っています。卵を二つだけ使ってください。','ja-fr'),
)
