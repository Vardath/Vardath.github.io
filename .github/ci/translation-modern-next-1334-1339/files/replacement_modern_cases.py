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
    Case(1334, 24, 'Indonesian', 'English', 'Petugas membawa empat kotak kecil ke gudang pada Senin. Jangan buang kotak biru sampai kepala toko datang pada Kamis pagi.', 'id-en'),
    Case(1335, 33, 'Marathi', 'English', 'बुधवारी सकाळी तीन जुनी पुस्तके कार्यालयात आणा. व्यवस्थापक येईपर्यंत लाल पेटी उघडू नका.', 'mr-en'),
    Case(1336, 36, 'Nepali', 'English', 'रामले बुधबार तीनवटा हरिया कप किन्यो तर रातो कप किनेन। पसल शुक्रबार बिहान आठ बजेसम्म बन्द रहनेछ।', 'indic-specialist'),
    Case(1337, 50, 'Ukrainian', 'English', 'Олена поклала два нові ключі в шухляду, а старий ключ залишила на столі. Не відкривайте шухляду до середи.', 'uk-en'),
    Case(1338, 43, 'Amharic', 'English', 'ሳራ ትናንት ሁለት ቀይ መጽሐፍት ገዛች። ሰኞ ጠዋት ወደ ሱቁ ትመለሳለች፤ ቦርሳውን አትወስድም።', 'am-en'),
    Case(1339, 40, 'Lao', 'English', 'ມື້ວານນີ້ຂ້ອຍຊື້ປຶ້ມສາມຫົວ. ມື້ອື່ນລາວຈະມາເອົາກະເປົາສີຟ້າ ແຕ່ຈະບໍ່ເອົາກະເປົາສີແດງ.', 'multilingual'),
    Case(1346, 70, 'Chinese', 'German', '星期二的展览改到星期三下午两点开始。请把三张蓝色门票留在柜台，不要带回家。', 'zh-de'),
    Case(1347, 60, 'English', 'Welsh', 'Please bring the two red folders to the reception desk on Wednesday morning. The office will close at noon, but the workshop stays open until four.', 'multilingual'),
    Case(1348, 14, 'Chinese', 'English', '司机昨天送来了三箱苹果，却没有带来橙子。请在周五中午之前把橙子送到厨房。', 'zh-en'),
    Case(1349, 61, 'French', 'German', 'Le musée n’ouvrira pas lundi matin. Veuillez rapporter les deux dossiers verts au bureau mardi avant midi.', 'fr-de'),
    Case(1350, 54, 'Hungarian', 'English', 'A könyvtár csütörtökön fél háromkor bezár. A három kölcsönzött könyvet szerda délelőtt kell visszavinni, nem pénteken.', 'hu-en'),
    Case(1351, 41, 'Tagalog', 'English', 'Bumili si Mila ng tatlong asul na kuwaderno kahapon, ngunit hindi siya bumili ng lapis. Ibabalik niya ang dalawang lumang aklat sa Lunes ng umaga.', 'tl-en'),
    Case(1352, 42, 'Swahili', 'English', 'Amina aliweka funguo mbili juu ya meza jana. Usifungue kabati la kijani mpaka mlinzi arudi Jumatatu asubuhi.', 'sw-en'),
    Case(1353, 44, 'Yoruba', 'English', 'Adé fi ìwé méjì sí orí tábìlì ní ọjọ́ Ajé. Má ṣe ṣí àpótí pupa títí di òwúrọ̀ ọjọ́bọ̀.', 'yo-en'),
    Case(1354, 45, 'Hausa', 'English', 'Musa ya ajiye littattafai uku a kan tebur ranar Laraba. Kada a buɗe akwatin shuɗi har sai ya dawo ranar Juma’a da safe.', 'ha-en'),
    Case(1355, 46, 'Somali', 'English', 'Sahra waxay laba buug ku reebtay xafiiska Arbacadii. Ha furin sanduuqa buluugga ah ilaa ay soo noqoto Sabtida subaxdeeda.', 'multilingual'),
    Case(1356, 59, 'Icelandic', 'English', 'Jón skildi eftir þrjár bláar möppur á skrifborðinu á miðvikudag. Ekki opna rauða kassann fyrr en á föstudagsmorgun.', 'is-en'),
    Case(1357, 57, 'Norwegian', 'English', 'Bussen går klokka halv elleve på torsdag. Kjøp de tre billettene onsdag ettermiddag, ikke på avreisedagen.', 'no-en'),
    Case(1358, 47, 'Persian', 'English', 'پیش از روشن کردن دستگاه، دو پیچ کوچک را سفت کنید. تا وقتی چراغ سبز روشن نشده است، درپوش فلزی را برندارید.', 'fa-en'),
    Case(1359, 49, 'Polish', 'English', 'Marek położył trzy niebieskie książki na górnej półce, a czerwoną oddał Marii. Nie zabieraj niebieskich książek przed piątkiem.', 'pl-en'),
    Case(1360, 28, 'Urdu', 'English', 'منگل کی صبح تین سبز کتابیں میز پر رکھ دیں۔ جب تک استاد واپس نہ آئے سرخ صندوق نہ کھولیں۔', 'ur-en'),
    Case(1361, 69, 'Japanese', 'French', '田中さんは水曜日に青い書類を三部受付に預けました。金曜日の正午まで赤い封筒を開けないでください。', 'ja-fr'),
    Case(1362, 22, 'Vietnamese', 'English', 'Y tá đã mang ba lọ thuốc đến phòng khám vào sáng thứ Tư. Không mở hộp màu đỏ trước khi dược sĩ trở lại vào thứ Sáu.', 'vi-en'),
    Case(1363, 63, 'Spanish', 'French', 'Cierra la ventana pequeña cuando llegue la directora, pero deja la puerta principal abierta. Coloca los tres cuadernos verdes en el cajón de arriba.', 'multilingual'),
    Case(1364, 65, 'English', 'Portuguese (Portugal)', 'Please buy the two return train tickets at the station ticket office on Tuesday. Take the bus to the market, but do not leave the suitcase at the bus stop.', 'multilingual'),
    Case(1366, 23, 'English', 'Thai', 'The swimming pool opens at seven in the morning on Friday. Please return the three borrowed towels to the reception desk before you leave, not on Saturday.', 'multilingual'),
)
