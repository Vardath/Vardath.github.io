"""Original held-out tasks; no expected answer or rubric enters the runtime."""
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
 Case(1601,101,'English','French','The pressure gauge reads 3.2 bar while the pump is idle. If it falls below 2.8 bar during operation, stop the pump and record the time; do not reset the gauge until the technician has inspected it.','en-fr'),
 Case(1602,102,'English','German','Although the apartment was advertised as furnished, the tenant found only a table and two chairs. The landlord offered to replace the missing items within ten days, but never agreed to reduce the rent.','en-de'),
 Case(1603,103,'Spanish','English','Apenas había amanecido cuando los pescadores regresaron al puerto. La niebla ocultaba el faro, pero el sonido de la campana les permitió encontrar la entrada sin acercarse a las rocas.','es-en'),
 Case(1604,104,'French','English','Le musée ne ferme pas le mardi, contrairement à ce que dit le dépliant. L’accès à la salle des cartes est gratuit pour les enfants de moins de douze ans accompagnés d’un adulte.','fr-en'),
 Case(1605,105,'German','English','Die Rechnung wurde bereits am 18. Mai bezahlt. Bitte senden Sie uns keine zweite Zahlungsaufforderung, sondern bestätigen Sie schriftlich, dass der offene Betrag null Euro beträgt.','de-en'),
 Case(1606,106,'Russian','English','Если поезд опоздает больше чем на двадцать минут, позвони мне, а не водителю. Я буду ждать у северного входа в вокзал, пока ты не сообщишь об изменении плана.','ru-en'),
 Case(1607,107,'Arabic','English','لم يرفض المهندس الاقتراح، ولكنه طلب تجربة الجهاز في الماء العذب قبل استخدامه في البحر. وأوضح أن النتيجة الأولى لا تكفي لإثبات نجاح التصميم.','ar-en'),
 Case(1608,108,'Chinese','English','她本来打算把会议推迟到下个月，后来发现客户周四就要离开。虽然材料还没准备齐，她还是决定先讨论预算，合同留到以后再签。','zh-en'),
 Case(1609,109,'Japanese','English','先週お借りした本を返しに来ました。受付の方がいらっしゃらなかったので、机の上ではなく、返却箱に入れておきました。どうぞよろしくお願いいたします。','ja-en'),
 Case(1610,110,'Korean','English','비가 그치더라도 다리 밑의 산책로는 이용하지 마십시오. 수위가 충분히 낮아지고 안전 점검이 완료된 후에만 통행이 재개됩니다.','ko-en'),
 Case(1611,111,'Portuguese','English','Quando a avó começou a contar a história, todos se calaram. Ela não se lembrava do nome da aldeia, mas descreveu com precisão a ponte de madeira que atravessava o rio.','pt-en'),
 Case(1612,112,'Dutch','English','De bestelling is wel verzonden, maar nog niet afgeleverd. Bewaar het betalingsbewijs en meld het pas als vermist wanneer de afgesproken bezorgtermijn is verstreken.','nl-en'),
 Case(1613,113,'Swedish','English','Trots att båda vägarna leder till samma by är den östra vägen stängd för lastbilar. Förare av personbilar får använda den, förutsatt att de inte kör fortare än trettio kilometer i timmen.','sv-en'),
 Case(1614,114,'Turkish','English','Kütüphaneci, el yazmasının aslını dışarı çıkarmamıza izin vermedi. Bunun yerine renkli bir kopya hazırladı ve eksik olan iki sayfanın daha sonra başka bir arşivden getirileceğini söyledi.','tr-en'),
 Case(1615,115,'Hebrew','English','היא לא ביקשה לבטל את ההזמנה אלא לשנות את כתובת המשלוח. אם החבילה כבר יצאה מהמחסן, יש ליצור קשר עם חברת השליחויות לפני שמגישים בקשה חדשה.','he-en'),
 Case(1616,116,'Vietnamese','English','Mặc dù trời đã tạnh mưa, người hướng dẫn vẫn yêu cầu cả nhóm đợi thêm mười lăm phút. Đường xuống thung lũng còn trơn, nhất là ở đoạn gần thác nước.','vi-en'),
 Case(1617,117,'Persian','English','قرار نبود کارگاه امروز تعطیل شود. اما چون دستگاه اصلی از کار افتاد، مدیر از کارکنان خواست تا ساعت دو بعدازظهر منتظر بمانند و سپس به خانه بروند.','fa-en'),
 Case(1618,118,'Ukrainian','English','Лист надійшов у середу, але відповідь потрібно було надіслати ще у вівторок. Олена пояснила, що затримка сталася через неправильну адресу, а не через відсутність документів.','uk-en'),
 Case(1619,119,'English','Hindi','The water sample from the eastern well contained less salt than the sample from the western well. The scientist repeated the measurement twice before publishing the result, because the first instrument had not been calibrated.','indic-specialist'),
 Case(1620,120,'English','Tamil','At the end of the story, the traveller discovers that the stranger had kept his promise. She decides to leave the lamp burning in the tower each night, not because she expects him to return, but so other travellers can find their way.','indic-specialist'),
)
