"""New held-out source passages; independent expected meaning retained externally."""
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
 Case(1631,22,'Vietnamese','English','Nhân viên nhà thuốc nói rằng thuốc chỉ có thể được nhận sau khi bác sĩ ký đơn. Chị Mai hẹn quay lại vào chiều thứ Năm, chứ không phải sáng thứ Sáu.','vi-en'),
 Case(1632,47,'Persian','English','مریم کتاب‌های امانت گرفته شده را به کتابخانه برگرداند، اما تا زمانی که نگهبان کلید را نیاورد، نتوانست در اتاق مطالعه را باز کند.','fa-en'),
 Case(1633,49,'Polish','English','Przed zamknięciem warsztatu proszę wyłączyć lampę nad stołem, ale nie odłączać lodówki od prądu. W poniedziałek przyjedzie elektryk.','pl-en'),
 Case(1634,50,'Ukrainian','English','У п’ятницю Андрій залишив три запечатані конверти в нижній шухляді. Він попросив Олену не відкривати їх до повернення керівника.','uk-en'),
 Case(1635,57,'Norwegian (Bokmål)','English','Kurset begynner klokken halv elleve, men dørene åpnes en halv time tidligere. Deltakerne må ha med de blå mappene, ikke kartene.','no-en'),
 Case(1636,59,'Icelandic','English','Bókasafnið er lokað á fimmtudögum vegna viðgerða. Ef þú þarft að skila bók geturðu sett hana í skilakassann við innganginn.','is-en'),
 Case(1637,61,'French','German','La responsable a demandé aux visiteurs de ne pas déplacer les chaises avant la fin du spectacle. Elle leur a expliqué que les sièges du premier rang étaient réservés aux musiciens.','fr-de'),
 Case(1638,69,'Japanese','French','会議の場所が変更になりましたので、明日は旧館ではなく新館の二階にお越しください。書類は受付に預けていただければ幸いです。','ja-fr'),
 Case(1639,70,'Chinese','German','王老师本来准备周二到博物馆，可是她发现那天不对公众开放。她于是改订了周三的车票，并请同事保留两张门票。','zh-de'),
 Case(1640,28,'Urdu','English','جمعرات کی صبح زینب نے دکان کی پچھلی کھڑکی بند کی اور چابی اپنے بھائی کو دے دی۔ اس نے کہا کہ بارش رکنے تک کھڑکی دوبارہ نہ کھولنا۔','ur-en'),
)
