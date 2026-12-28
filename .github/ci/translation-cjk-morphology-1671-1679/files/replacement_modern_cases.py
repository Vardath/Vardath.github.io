"""Independent source-only holdouts for Japanese grammar and unspaced citation review."""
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
 Case(1671,69,'Japanese','French','山田さんは新しい切符を買わず、古い切符を駅員に見せました。明日の午前十時までに北口へ来てください。','ja-fr'),
 Case(1672,139,'Japanese','English','鈴木先生が借りた本は三冊ですが、返したのは二冊だけです。残りの一冊は金曜日までに返す予定です。','ja-en'),
 Case(1673,140,'Japanese','French','佐藤さんは薬を飲んだ後で眠くなりました。車を運転しないで、駅まで妹に送ってもらってください。','ja-fr'),
 Case(1674,141,'Japanese','English','川の水位が一メートル以上上がったら、南側の門を閉めてください。北側の門は閉めないでください。','ja-en'),
 Case(1675,142,'Japanese','English','昨日、手紙は届きませんでしたが、今朝、郵便受けに二通入っていました。どちらも大阪から来たものです。','ja-en'),
 Case(1676,143,'Japanese','French','田中さんは会議を来週の月曜日に延期したわけではありません。開始時刻を午後一時から二時に変更しただけです。','ja-fr'),
 Case(1677,144,'Japanese','English','祖母からもらった時計は壊れていますが、捨てるつもりはありません。修理にいくらかかるか聞きたいです。','ja-en'),
 Case(1678,145,'Mandarin Chinese','English','李女士上周没有取消预约，只是把时间从上午九点改到了十一点。请不要再发取消通知。','zh-en'),
 Case(1679,146,'Mandarin Chinese','German','这三张照片都不是王先生拍的。第一张是他姐姐拍的，另外两张是在北京买的。','zh-de'),
)
