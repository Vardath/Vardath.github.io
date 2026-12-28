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
    Case(1221,36,'Nepali','English','भोलि बिहान नौ बज्नुअघि पुराना दुई चाबी कार्यालयको माथिल्लो दराजमा राख्नुहोस्। चौकीदार नफर्केसम्म रातो ढोका नखोल्नुहोस्।','indic-specialist'),
    Case(1222,98,'German','English','Der Schlossführer erklärte, dass das Schloss an der Tür des alten Schlosses ausgewechselt werden muss. Die zwei Schlüssel bleiben bis Donnerstag im Büro.','de-en'),
    Case(1223,6,'German','English','Die Technikerin hat drei beschädigte Sensoren zurückgeschickt, aber den neuen Sensor behalten. Der Monteur soll diesen erst nach dem Mittagessen anschließen.','de-en'),
    Case(1224,70,'Chinese','German','请把两本新书放在右边的书架上，不要放在桌子下面。明天早上六点以前，李女士需要那两本书。','zh-de'),
    Case(1225,66,'Italian','German','La bibliotecaria ha lasciato tre chiavi nella tasca interna del cappotto. Non aprire la porta piccola prima che il custode ritorni domani mattina.','it-de'),
    Case(1226,63,'Spanish','French','La directora dejó tres carpetas verdes en el estante superior. No abras el cajón de abajo antes del regreso de la secretaria.','multilingual'),
    Case(1227,65,'English','Portuguese (Portugal)','The school caretaker left the two small notebooks in the lift. Please bring them to the first floor, not the ground floor, before half past nine.','multilingual'),
    Case(1228,38,'Burmese','English','မနက်ဖြန် နံနက် ကိုးနာရီ မတိုင်မီ အနီရောင် စာအုပ်သုံးအုပ်ကို စာကြည့်တိုက်သို့ ပြန်ပို့ပါ။ စာကြည့်တိုက်မှူး ပြန်မလာမချင်း ပြတင်းပေါက်ကြီးကို မဖွင့်ပါနှင့်။','multilingual'),
    Case(1229,14,'Chinese','English','博物馆管理员星期三把四张旧地图放进了黑色柜子的上层。新地图不能放进去，直到馆长检查完毕。','multilingual'),
    Case(1230,33,'Marathi','English','शुक्रवारी सकाळी सात वाजण्यापूर्वी दोन हिरव्या बाटल्या कार्यालयात पोहोचवा. व्यवस्थापक परत येईपर्यंत जुने कपाट उघडू नका.','mr-en'),
    Case(1231,34,'Gujarati','English','મંગળવારે બપોર પહેલાં ત્રણ જૂની ચાવીઓ ગ્રંથાલયમાં પહોંચાડો. સંચાલક પાછા ન આવે ત્યાં સુધી નાનો દરવાજો ખોલશો નહીં.','indic-specialist'),
    Case(1232,35,'Punjabi','English','ਬੁੱਧਵਾਰ ਸਵੇਰੇ ਅੱਠ ਵਜੇ ਤੋਂ ਪਹਿਲਾਂ ਦੋ ਲਾਲ ਕਿਤਾਬਾਂ ਲਾਇਬ੍ਰੇਰੀ ਵਿੱਚ ਪਹੁੰਚਾਓ। ਅਧਿਆਪਕ ਵਾਪਸ ਆਉਣ ਤੱਕ ਵੱਡਾ ਦਰਵਾਜ਼ਾ ਨਾ ਖੋਲ੍ਹੋ।','indic-specialist'),
    Case(1233,31,'Kannada','English','ಗುರುವಾರ ಬೆಳಿಗ್ಗೆ ಏಳು ಗಂಟೆಯ ಮೊದಲು ಎರಡು ಕೆಂಪು ಪುಸ್ತಕಗಳನ್ನು ಕಚೇರಿಗೆ ತಲುಪಿಸಿ. ವ್ಯವಸ್ಥಾಪಕರು ಮರಳಿ ಬರುವವರೆಗೆ ಹಳೆಯ ಬಾಗಿಲನ್ನು ತೆರೆಯಬೇಡಿ.','indic-specialist'),
    Case(1234,59,'Icelandic','English','Sigríður færði þrjár gamlar bækur í bókasafnið á mánudagsmorgni. Ekki opna norðurdyrnar fyrr en safnvörðurinn kemur aftur.','is-en'),
    Case(1235,60,'English','Welsh','The librarian placed four red notebooks on the highest shelf. Do not remove the new notebook before the head teacher arrives on Tuesday morning.','multilingual'),
    Case(1236,47,'Persian','English','پیش از جدا کردن کابل، هر چهار پیچ شل را سفت کنید. اگر چراغ زرد چشمک می‌زند، کلید اصلی را فشار ندهید.','fa-en'),
    Case(1237,48,'Turkish','English','Kırmızı çantayı dolabın alt rafına koyun. Çantanın içindeki üç küçük kutuyu teknisyen gelmeden açmayın.','tr-en'),
    Case(1238,49,'Polish','English','Marta zwróciła trzy stare karty biblioteczne, ale zatrzymała nową. Nie zabierajcie jej z biurka do środy rano.','pl-en'),
    Case(1239,28,'Urdu','English','جمعہ کی صبح آٹھ بجے سے پہلے تین پرانی کتابیں دفتر پہنچا دیں۔ نیا ڈبہ نہ کھولیں جب تک نگران اس کی مہر نہ دیکھ لے۔','ur-en'),
    Case(1240,29,'English','Tamil','The mechanic borrowed two spanners from the workshop yesterday. He must return both before noon on Wednesday, but may keep the spare gloves until Friday.','indic-specialist'),
    Case(1241,50,'Ukrainian','English','Роздрукуйте чотири примірники нового звіту до дев’ятої години ранку. Не викидайте старий звіт, а покладіть його у верхню шухляду.','uk-en'),
    Case(1242,51,'Czech','English','Přestože čerpadlo běží, neotvírejte hlavní ventil, pokud zelená kontrolka zhasne. Zavolejte technikovi a počkejte na jeho písemné potvrzení.','cs-en'),
    Case(1243,52,'Slovak','English','Jana nekúpila štyri lístky, ale iba tri. Platnosť sa končí v stredu vrátane; lístky neplatia vo vlaku.','sk-en'),
    Case(1244,54,'English','Hungarian','The baker has put four poppy-seed buns beside the rye bread. Do not wrap the warm buns until they have cooled; the customer returns at half past ten.','en-hu'),
    Case(1245,56,'English','Swedish','The museum received three ancient maps yesterday. Keep the oldest one at the entrance desk, and return the other two to the top drawer before the curator arrives.','en-sv'),
    Case(1246,57,'Norwegian','English','Selv om toget er forsinket til klokken halv fire, må vi levere de tre pakkene før lunsj. Ikke legg den røde pakken i det gamle skapet.','no-en'),
    Case(1247,72,'Modern Greek','Italian','Η Ελένη άφησε τρία μικρά κλειδιά στο πάνω συρτάρι. Ο Νίκος δεν πρέπει να ανοίξει τη μεγάλη πόρτα πριν επιστρέψει η υπεύθυνη το πρωί της Τετάρτης.','multilingual'),
    Case(1248,69,'Japanese','French','田中さんは古い地図を二枚返しましたが、新しい地図はまだ持っています。明日の午前九時までに受付で三枚の切符を受け取ってください。','ja-fr'),
    Case(1249,22,'Vietnamese','English','Đặt ba lọ thuốc nhỏ vào ngăn trên của tủ lạnh. Không được mở lọ lớn màu xanh trước khi dược sĩ quay lại vào sáng thứ Năm.','vi-en'),
    Case(1250,23,'English','Thai','The nurse left two sealed samples in the refrigerator, not the freezer. Do not remove either sample before the laboratory technician arrives on Thursday morning.','multilingual'),
    Case(1251,61,'French','German','La gardienne a rapporté trois livres à la bibliothèque lundi matin. Ne rapportez pas le quatrième avant que le bibliothécaire ait réparé sa couverture.','fr-de'),
    Case(1252,62,'German','Spanish','Bitte schicken Sie die drei kaputten Lampen heute zurück. Behalten Sie die vierte Lampe bis Freitag, aber schließen Sie sie nicht an.','de-es'),
)
