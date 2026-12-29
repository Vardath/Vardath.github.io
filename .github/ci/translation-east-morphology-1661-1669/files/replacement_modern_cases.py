"""Independent source-only holdouts for new English and Chinese grammar packs."""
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
 Case(1661,130,'English','German','Do not switch off the cooling fan until Dr. Bell has recorded the temperature. If it rises above 42 degrees Celsius, open the side panel and notify the technician.','en-de'),
 Case(1662,131,'English','French','The coach told Amelia that she could borrow the red bicycle, but not the blue one. She promised to return it before sunset on Thursday.','en-fr'),
 Case(1663,132,'English','Portuguese','The shipment was delayed by two days because the eastern bridge was closed. Despite the delay, all twelve crates arrived intact.','en-pt'),
 Case(1664,133,'Mandarin Chinese','English','刘医生星期五上午不在诊所。请把检查报告交给陈护士，下午三点以后再打电话。','zh-en'),
 Case(1665,134,'Mandarin Chinese','German','赵先生把两本旧书送给了妹妹，却没有拿走桌上的新书。第二天早上，他发现妹妹已经搬走了。','zh-de'),
 Case(1666,135,'Mandarin Chinese','English','请先关闭左边的阀门，不要碰右边的开关。如果水位低于三米，就启动备用泵。','zh-en'),
 Case(1667,136,'Mandarin Chinese','German','周老师说，星期二的会议提前了半个小时。请在八点半以前到图书馆，并带上身份证。','zh-de'),
 Case(1668,137,'English','Swedish','Neither the landlord nor the carpenter had the key. The tenant, Ingrid, left a spare key in the envelope under the doormat.','en-sv'),
 Case(1669,138,'English','Danish','I had expected the rain to stop by noon, but it continued until evening. We never reached the island, although the ferry was still running.','en-da'),
)
