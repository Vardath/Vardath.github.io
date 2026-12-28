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
    Case(1262,40,'Lao','English','ເຮືອຂ້າມຟາກບໍ່ແລ່ນໃນວັນອາທິດ. ປີ້ສອງໃບທີ່ຂ້ອຍຊື້ມື້ວານນີ້ຍັງໃຊ້ໄດ້ໃນວັນຈັນ.','multilingual'),
    Case(1263,41,'Tagalog','English','Hindi bumili si Lorna ng bagong sapatos noong Sabado. Pinaayos niya ang lumang pares at babalikan ito bukas pagkatapos ng tanghalian.','tl-en'),
    Case(1264,42,'Swahili','English','Amina alifika hospitalini saa mbili asubuhi, lakini hakumwona daktari. Aliambiwa arudi Jumatano akiwa na fomu mbili zilizojazwa.','sw-en'),
    Case(1265,43,'Amharic','English','ሁለቱ ተማሪዎች ትናንት ወደ ቤተ መጻሕፍት ሄዱ። መምህራቸው ግን አርብ ድረስ አይመጣም።','am-en'),
    Case(1266,44,'Yoruba','English','Adé rà ìwé mẹ́ta ní ọjọ́ Ajé, ṣùgbọ́n kò san owó fún ìwé kẹrin. Yóò padà sí ilé ìtajà lọ́la.','yo-en'),
    Case(1267,45,'Hausa','English','Amina ta sayi littattafai uku jiya, amma ba ta sayi sabuwar jaka ba. Za ta koma kasuwa ranar Juma’a da safe.','ha-en'),
    Case(1268,46,'Somali','English','Maryan waxay shalay maktabadda ka amaahatay laba buug. Ma celin doonto ilaa Isniinta soo socota.','multilingual'),
    Case(1269,53,'Romanian','English','Mara a cumpărat o rochie albastră, nu una verde. Trebuie să o schimbe până vineri, deoarece fermoarul s-a rupt.','multilingual'),
    Case(1270,24,'Indonesian','English','Rapat dipindahkan dari Selasa ke Kamis pagi karena ruang utama sedang diperbaiki. Peserta tidak perlu membawa laporan lama, tetapi harus menyiapkan dua salinan laporan baru.','id-en'),
    Case(1271,25,'English','Malay','The nurse has already checked the patient temperature. The doctor will return at midday; no visitors are allowed in the ward until then.','multilingual'),
    Case(1272,36,'Nepali','English','मायाले हिजो रातो झोला किनेकी थिइन्, तर हरियो झोला किनिनन्। पसल सोमबार बिहान दस बजेसम्म बन्द हुनेछ।','indic-specialist'),
    Case(1273,59,'Icelandic','English','Bókasafnið verður lokað á laugardaginn vegna viðgerða. Skila þarf bókunum tveimur fyrir hádegi á föstudag; annars verður sekt lögð á.','is-en'),
    Case(1274,70,'Chinese','German','周六的演出取消了，但星期天的演出仍然照常举行。请保留两张原来的门票，不必另买。','zh-de'),
    Case(1275,33,'Marathi','English','रविवारी संग्रहालय बंद असेल. दोन तिकिटांचे पैसे गुरुवारी दुपारपूर्वी परत मिळतील; तिसरे तिकीट मात्र वैध आहे.','mr-en'),
    Case(1276,23,'English','Thai','The train from Chiang Mai has been delayed by forty minutes. Passengers with seats in the second carriage should remain on platform three.','multilingual'),
    Case(1277,60,'English','Welsh','The bridge will be open to pedestrians tomorrow morning, but vehicles cannot cross until the following Monday. The bus will leave from outside the school.','multilingual'),
    Case(1278,72,'Modern Greek','Italian','Το μουσείο θα παραμείνει κλειστό τη Δευτέρα λόγω εργασιών. Τα δύο εισιτήρια ισχύουν την Τρίτη, αλλά όχι την Τετάρτη.','multilingual'),
    Case(1279,57,'Norwegian','English','Biblioteket stenger klokka halv seks på torsdag. De to bøkene må leveres tilbake før det stenger, men den gamle avisen kan beholdes.','no-en'),
    Case(1280,14,'Chinese','English','昨天寄出了三份旧合同，新的合同还没有签字。秘书必须在星期五中午之前收到那三份合同。','multilingual'),
    Case(1281,61,"French","German","L'exposition commence jeudi à dix heures. Les enfants de moins de douze ans entrent gratuitement, mais les adultes doivent réserver leurs billets à l'avance.","fr-de"),
    Case(1282,47,'Persian','English','پیش از روشن کردن دستگاه، دو مهرهٔ شل را محکم کنید. تا وقتی چراغ سبز نشده است، درپوش را باز نکنید.','fa-en'),
    Case(1283,49,'Polish','English','Pociąg nie kursuje we wtorek z powodu napraw. Dwa bilety zachowują ważność do piątku wieczorem.','pl-en'),
    Case(1284,28,'Urdu','English','بدھ کی دوپہر سے پہلے دو سرخ لفافے دفتر میں پہنچا دیں۔ منیجر کے دستخط کرنے تک سفید لفافہ نہ کھولیں۔','ur-en'),
    Case(1285,69,'Japanese','French','田中さんは古い鍵を三本返しましたが、新しい鍵はまだ持っています。明日の午後四時までに受付でその鍵を返してください。','ja-fr'),
    Case(1286,22,'Vietnamese','English','Dược sĩ đặt hai lọ thuốc màu đỏ trên kệ dưới. Đừng mở chúng trước khi bác sĩ kiểm tra đơn thuốc vào sáng thứ Sáu.','vi-en'),
    Case(1287,29,'English','Tamil','The carpenter borrowed three hammers from the workshop on Monday. She must return all three before noon on Thursday, but can keep the spare nails until Saturday.','indic-specialist'),
    Case(1288,98,'German','English','Die Bank hat ihre Filiale neben der Parkbank geschlossen. Die beiden Mitarbeiter arbeiten ab Montag in einer anderen Filiale.','de-en'),
    Case(1289,63,'Spanish','French','No abras la puerta del almacén antes de que llegue la encargada. Deja las dos llaves pequeñas encima de la mesa.','multilingual'),
    Case(1290,65,'English','Portuguese (Portugal)','The bus leaves the town hall at a quarter past seven on Tuesday morning. Passengers must buy two tickets before boarding, not afterwards.','multilingual'),
    Case(1291,35,'Punjabi','English','ਸ਼ੁੱਕਰਵਾਰ ਦੁਪਹਿਰ ਤੋਂ ਪਹਿਲਾਂ ਦੋ ਪੁਰਾਣੇ ਨਕਸ਼ੇ ਦਫ਼ਤਰ ਵਿੱਚ ਪਹੁੰਚਾਓ। ਮੈਨੇਜਰ ਦੇ ਵਾਪਸ ਆਉਣ ਤੱਕ ਛੋਟੀ ਖਿੜਕੀ ਨਾ ਖੋਲ੍ਹੋ।','indic-specialist'),
)
