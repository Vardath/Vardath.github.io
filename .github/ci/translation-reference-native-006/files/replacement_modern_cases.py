# Source-only fresh modern holdouts. Independent semantic rubrics remain separate.
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str="hymt3"
CASES=(
    Case(2377, 2373, 'Thai', 'English', 'พรุ่งนี้อย่าโทรหาแม่ก่อนหกโมงเช้า หลังสองทุ่มครึ่งให้ส่งจดหมายสามฉบับไปที่สำนักงาน'),
)
