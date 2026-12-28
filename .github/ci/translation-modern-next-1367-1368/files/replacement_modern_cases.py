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
    Case(1367, 72, 'Greek', 'Italian', 'Η Μαρία άφησε τρία κόκκινα τετράδια στο γραφείο την Τρίτη. Μην ανοίξετε το μπλε κουτί μέχρι να επιστρέψει την Παρασκευή.', 'multilingual'),
    Case(1368, 57, 'Norwegian', 'English', 'Møtet begynner klokka halv ni fredag morgen. Legg de fire grønne mappene på bordet torsdag kveld, ikke fredag.', 'no-en'),
    Case(1371, 36, 'Nepali', 'English', 'मीना शनिबार दिउँसो दुईवटा निला झोला किन्न बजार गइन्। पसल खुल्नुअघि रातो झोला नलिनुहोस्।', 'indic-specialist'),
    Case(1372, 70, 'Chinese', 'German', '小李周四下午三点在车站等你。请把两件绿色外套带来，不要带红色的。', 'multilingual'),
    Case(1373, 49, 'Polish', 'English', 'Anna wysłała trzy małe paczki do Krakowa w poniedziałek. Nie wyrzucaj paragonu, dopóki nie dostaniesz potwierdzenia w środę.', 'pl-en'),
    Case(1374, 46, 'Somali', 'English', 'Axmed wuxuu iibsaday saddex koob oo cagaaran Isniintii. Albaabka casaanka ah ha furin ka hor subaxda Khamiista.', 'multilingual'),
    Case(1375, 54, 'Hungarian', 'English', 'A bolt pénteken fél ötkor zár. A két kék táskát csütörtök reggel kell visszavinni, nem szombaton.', 'hu-en'),
    Case(1381, 61, 'French', 'German', 'Nadia a oublié ses deux clés au bureau mercredi soir. Rendez-les à Nadia jeudi avant neuf heures, pas au gardien.', 'fr-de'),
    Case(1382, 28, 'Urdu', 'English', 'جمعرات کی صبح چار نیلے کپ کھڑکی کے پاس رکھیں۔ استاد کے آنے تک سبز دروازہ بند رکھیں۔', 'multilingual'),
    Case(1383, 43, 'Amharic', 'English', 'አቤል ትናንት ሦስት ሰማያዊ ደብተሮች ገዛ። አርብ ጠዋት ወደ ቢሮው ይመለሳል፤ ቀዩን ቦርሳ አይወስድም።', 'multilingual'),
    Case(1384, 59, 'Icelandic', 'English', 'Anna skildi eftir tvo græna lykla í eldhúsinu á þriðjudag. Ekki taka rauðu töskuna fyrr en á fimmtudagsmorgun.', 'is-en'),
    Case(1385, 63, 'Spanish', 'French', 'Deja los dos abrigos azules en el armario antes del mediodía. No cierres la ventana grande hasta que llegue la enfermera.', 'multilingual'),
    Case(1386, 50, 'Ukrainian', 'English', 'Ірина залишила три зелені зошити на столі в понеділок. Не забирайте синю сумку до п’ятниці.', 'uk-en'),
    Case(1389, 22, 'Vietnamese', 'English', 'Dược sĩ đưa cho Lan hai hộp thuốc vào sáng thứ Tư. Không mở hộp màu đỏ trước khi bác sĩ đến.', 'vi-en'),
    Case(1390, 24, 'Indonesian', 'English', 'Petugas perpustakaan menyimpan tiga buku hijau di rak atas pada hari Selasa. Jangan buka kotak biru sampai Rina kembali.', 'id-en'),
    Case(1391, 47, 'Persian', 'English', 'مریم روز پنج‌شنبه صبح سه دفتر آبی خرید. تا ساعت چهار بعدازظهر در قرمز را باز نکنید.', 'multilingual'),
    Case(1392, 69, 'Japanese', 'French', '木曜日の朝、駅で青いかばんを二つ受け取ってください。田中さんが戻るまで、赤い箱を開けないでください。', 'multilingual'),
    Case(1393, 45, 'Hausa', 'English', 'Aisha ta sayi littattafai uku a ranar Talata. Kada ku buɗe jan akwatin kafin ta dawo ranar Juma’a.', 'multilingual'),
    Case(1394, 41, 'Tagalog', 'English', 'Iniwan ni Rosa ang dalawang berdeng payong sa opisina noong Martes. Huwag kunin ang pulang bag hanggang bumalik si Rosa sa Biyernes.', 'multilingual'),
    Case(1395, 44, 'Yoruba', 'English', 'Adé ra ìwé mẹ́ta ní ọjọ́ Ìṣẹ́gun. Má ṣí àpótí pupa náà títí di ọjọ́ Ẹtì.', 'multilingual'),
    Case(1396, 23, 'English', 'Thai', 'Leave the two green notebooks beside the window on Thursday morning. Do not give the blue bag to the driver before noon.', 'multilingual'),
    Case(1397, 40, 'Lao', 'English', 'ມື້ວານນີ້ ນາງນ້ອຍໄດ້ຊື້ປຶ້ມສອງຫົວ. ກະລຸນາມາເອົາກະເປົາສີຂຽວມື້ອື່ນ ກ່ອນທ່ຽງ.', 'multilingual'),
    Case(1398, 60, 'English', 'Welsh', 'The shop closes at noon on Friday. Please leave the three blue notebooks beside the window before the manager arrives.', 'en-cy'),
    Case(1399, 42, 'Swahili', 'English', 'Juma aliweka vitabu vitatu vya kijani kwenye meza jana. Usichukue begi jekundu mpaka mwalimu arudi Jumatano asubuhi.', 'multilingual'),
    Case(1501, 29, 'English', 'Tamil', 'Meena left two old notebooks at the school on Monday morning. Please return them before Friday afternoon, but do not open the green box.', 'indic-specialist'),
)
