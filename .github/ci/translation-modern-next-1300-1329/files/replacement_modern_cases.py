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
 Case(1300,50,'Ukrainian','English','Марія залишила три старі листи в нижній шухляді, а новий конверт поклала на верхню полицю. Не відкривайте конверт до понеділка.','uk-en'),
 Case(1301,54,'Hungarian','English','A vonat pénteken fél tizenegykor indul. A két jegyet csütörtök délután kell megvenni, nem az indulás napján.','hu-en'),
 Case(1302,40,'Lao','English','ມື້ວານນີ້ຂ້ອຍສົ່ງຈົດໝາຍສອງສະບັບ. ມື້ອື່ນລາວຈະມາເອົາກ່ອງໃໝ່ ແຕ່ຈະບໍ່ເອົາກ່ອງເກົ່າ.','multilingual'),
 Case(1303,41,'Tagalog','English','Iniwan ni Rosa ang dalawang pulang payong sa opisina noong Martes. Hindi niya kukunin ang mga iyon hanggang Biyernes ng umaga.','tl-en'),
 Case(1304,42,'Swahili','English','Juma alikopa vitabu vitatu jana, lakini hakuchukua kamusi. Atavirudisha vitabu hivyo Alhamisi kabla ya chakula cha mchana.','sw-en'),
 Case(1305,43,'Amharic','English','ማርያም ትናንት ሦስት መጻሕፍት ገዛች፤ ግን ደብተር አልገዛችም። ቅዳሜ ጠዋት ወደ ሱቁ ትመለሳለች።','am-en'),
 Case(1306,44,'Yoruba','English','Bísí ra aṣọ pupa méjì ní àná, ṣùgbọ́n kò ra aṣọ aláwọ̀ ewé. Yóò padà sí ọjà ní ọjọ́ Ẹtì ní òwúrọ̀.','yo-en'),
 Case(1307,45,'Hausa','English','Aisha ta bar jakunkuna biyu a ofis ranar Talata. Ba za ta dauke su ba har sai ranar Asabar da safe.','ha-en'),
 Case(1308,46,'Somali','English','Faarax wuxuu Talaadadii soo iibsaday saddex qalin, laakiin ma iibsan buug. Wuxuu dukaanka ku noqon doonaa Khamiista subaxda.','multilingual'),
 Case(1309,53,'Romanian','English','Dan a lăsat două cutii mici în dulapul de sus. Nu vor fi deschise până joi dimineață, când se întoarce directorul.','multilingual'),
 Case(1310,24,'Indonesian','English','Teknisi membawa dua kabel baru ke bengkel pada Rabu. Kabel lama tidak boleh dibuang sebelum pengawas memeriksa sambungannya pada Jumat pagi.','id-en'),
 Case(1311,59,'Icelandic','English','Anna keypti tvo rauða bolla á mánudag en skilaði þeim á fimmtudag. Hún má ekki sækja nýju bollana fyrr en á laugardagsmorgun.','is-en'),
 Case(1312,70,'Chinese','German','周四的会议改到周五上午九点举行。请带上两份新报告，旧报告不必带来。','zh-de'),
 Case(1313,33,'Marathi','English','मंगळवारी दुपारपूर्वी दोन जुने नकाशे कार्यालयात आणा. व्यवस्थापक परत येईपर्यंत नवीन नकाशा उघडू नका.','mr-en'),
 Case(1314,23,'English','Thai','The museum will close at half past four on Wednesday. Visitors must return both audio guides before leaving, not at the ticket office tomorrow.','multilingual'),
 Case(1315,60,'English','Welsh','The library will close at noon on Friday, but the reading room will remain open until six. Please return the three books before noon.','en-cy'),
 Case(1316,72,'Modern Greek','Italian','Το τρένο της Τετάρτης ακυρώθηκε, αλλά τα δύο εισιτήρια ισχύουν για την Πέμπτη. Δεν χρειάζεται να αγοράσετε καινούργια.','multilingual'),
 Case(1317,57,'Norwegian','English','Møtet begynner klokka halv ni på tirsdag. De to nye kartene må være på bordet før møtet, men den gamle mappen kan ligge i skuffen.','no-en'),
 Case(1318,14,'Chinese','English','管理员昨天收到了两箱旧书，但没有收到新地图。请在星期四下午三点以前把地图送到办公室。','multilingual'),
 Case(1319,61,'French','German','La pharmacie ouvrira exceptionnellement samedi à huit heures. Ne venez pas vendredi : les trois boîtes seront disponibles seulement le lendemain.','fr-de'),
 Case(1320,47,'Persian','English','پس از برداشتن پوشش، دو مهرهٔ زنگ‌زده را عوض کنید. پیچ بزرگ را باز نکنید تا چراغ قرمز خاموش شود.','fa-en'),
 Case(1321,49,'Polish','English','Ewa zostawiła dwa zielone notesy w dolnej szufladzie, a czerwony oddała Annie. Nie zabieraj zielonych notesów przed czwartkiem.','pl-en'),
 Case(1322,28,'Urdu','English','جمعرات کی صبح دو نیلے ڈبے گودام میں رکھ دیں۔ نگران کے واپس آنے تک سرخ ڈبہ نہ کھولیں۔','ur-en'),
 Case(1323,69,'Japanese','French','佐藤さんは火曜日に古い地図を二枚返しました。新しい地図は受付に預けて、金曜日の朝まで開かないでください。','ja-fr'),
 Case(1324,22,'Vietnamese','English','Dược sĩ đã kiểm tra hai đơn thuốc vào sáng thứ Ba. Đừng lấy lọ màu xanh ra khỏi tủ cho đến khi bác sĩ trở lại vào thứ Năm.','vi-en'),
 Case(1325,29,'English','Tamil','The librarian lent Sita three history books on Thursday. She must return all three before noon on Monday, but she may keep the dictionary until Friday.','indic-specialist'),
 Case(1326,98,'German','English','Die Leiterin stellte die Leiter neben das Fenster. Die beiden Mitarbeiter sollen die Leiter erst am Donnerstagmorgen in den Keller bringen.','de-en'),
 Case(1327,63,'Spanish','French','Abre el cajón pequeño después de que llegue la encargada, pero no abras el armario grande. Deja las dos llaves junto al teléfono.','multilingual'),
 Case(1328,65,'English','Portuguese (Portugal)','The train for Porto departs at twenty past nine on Thursday morning. Buy both tickets at the ticket office before boarding, and keep the new timetable.','multilingual'),
 Case(1329,36,'Nepali','English','सीताले मंगलबार दुईवटा सेता कपडा किनिन् तर कालो कपडा किनिनन्। पसल बिहीबार बिहान नौ बजेसम्म बन्द हुनेछ।','indic-specialist'),
)
