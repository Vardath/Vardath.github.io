from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
CASES=(
    Case(1199,14,"Chinese","English","维修人员必须先检查北侧的备用水泵，再关闭主阀。直到压力下降到零，才可以拆下旧管道。"),
    Case(1200,9,"Dutch","English","De chauffeur heeft de kleine doos bij de achteringang neergezet, niet op de balie. De twee grotere dozen blijven tot donderdag in de vrachtwagen."),
    Case(1201,13,"Hebrew","English","יש לשמור את שלושת המפתחות במגירה העליונה עד יום שני. אל תמסרו את המפתח הכחול לאיש מלבד מנהלת המעבדה."),
    Case(1202,6,"German","English","Die Apothekerin hat den falschen Karton zurückgeschickt, aber die beiden kleinen Flaschen behalten. Der Fahrer soll sie erst am Freitag abholen."),
    Case(1169,98,"German","English","Als die Bank am Fluss überschwemmt wurde, stellte Jana ihre Tasche auf die trockene Bank am Eingang der Bankfiliale. Keine der drei Münzen ging verloren."),
    Case(1178,70,"Chinese","German","请把旧地图放进左边的抽屉，不要扔掉。明早八点以前，陈女士需要那张地图和两支铅笔。"),
    Case(1179,72,"Modern Greek","Italian","Η δασκάλα ζήτησε από τον Πέτρο να κρατήσει το παλιό τετράδιο και να επιστρέψει τα τρία καινούργια. Η προθεσμία είναι την ερχόμενη Τρίτη, όχι αύριο."),
    Case(1180,69,"Japanese","French","佐藤さんは白い傘を持ってこなかった。午後五時までに受付で黒い傘を受け取ってください。"),
    Case(1181,22,"Vietnamese","English","Hãy đặt hai lọ thuốc vào ngăn dưới của tủ lạnh. Không được dùng lọ đựng màu vàng nếu nắp đã bị mở."),
    Case(1182,23,"English","Thai","Before switching off the freezer, move the three ice packs to the lower compartment. The red container must remain frozen until Monday morning."),
    Case(1190,61,"French","German","La bibliothécaire a prêté trois livres à son frère, mais elle lui a demandé de garder le plus ancien à la maison. Rapportez les deux autres avant samedi."),
    Case(1191,62,"German","Spanish","Der Zug nach Dresden fährt heute nicht vom dritten, sondern vom fünften Gleis. Bitte warten Sie hinter der gelben Linie, bis er vollständig angehalten hat."),
    Case(1192,63,"Spanish","French","La enfermera dejó las dos llaves en el cajón de arriba. No abras el armario inferior hasta que vuelva la directora."),
    Case(1193,65,"English","Portuguese (Portugal)","The children left their school bags upstairs. Please take the lift to the second floor and bring the two blue bags down, not the black one."),
    Case(1194,66,"Italian","German","Maria non ha dimenticato il biglietto: lo ha lasciato nella tasca interna della giacca. Non aprire la busta fino a lunedì mattina."),
    Case(1206,47,"Persian","English","پیش از روشن کردن دستگاه، سه پیچ شل را محکم کنید. اگر چراغ سبز روشن نشد، از کلید قرمز استفاده نکنید."),
    Case(1207,48,"Turkish","English","Mavi kutuyu dolabın en üst rafına koyun. İçindeki iki şişeyi cuma sabahına kadar açmayın."),
    Case(1208,49,"Polish","English","Kierowniczka oddała tylko jeden klucz, a pozostałe dwa zostawiła w szufladzie. Nie należy ich zabierać przed czwartkiem."),
    Case(1209,50,"Ukrainian","English","До початку зустрічі роздрукуйте три копії нового договору. Старий документ не викидайте, а покладіть у нижню шухляду."),
    Case(1210,51,"Czech","English","Pokud se červená kontrolka rozsvítí, nezavírejte ventil. Nejprve zavolejte správci a počkejte na jeho písemný souhlas."),
    Case(1211,52,"Slovak","English","Ivana si nekúpila tri lístky, ale iba dva. Oba platia do nedele vrátane a nemožno ich použiť v autobuse."),
    Case(1212,53,"Romanian","English","Nu mutați cele două scaune de lângă fereastră. Masa cea mică trebuie dusă în sala de la etaj înainte de prânz."),
    Case(1213,24,"Indonesian","English","Jangan buka kotak kecil sebelum petugas memeriksa segelnya. Dua kotak besar harus dibawa ke gudang sebelah timur setelah jam delapan."),
    Case(1214,25,"English","Malay","The nurse moved the empty bottles to the upper shelf. Leave the three filled bottles in the fridge until the doctor has checked their labels."),
    Case(1215,54,"English","Hungarian","The bakery is closed on Monday, but not on Tuesday. Pick up the six small rolls at the rear entrance before nine in the morning."),
    Case(1216,56,"English","Swedish","The library received four new atlases yesterday. Keep the oldest atlas at the reception desk and put the other three on the lower shelf."),
    Case(1217,57,"Norwegian","English","Selv om møtet er utsatt til klokka tre, skal vi levere de to rapportene før lunsj. Ikke send den gamle rapporten til den nye lederen."),
    Case(1218,58,"English","Danish","The gardener will water the young trees before sunset. Do not prune the largest tree until the birds have left their nest."),
    Case(1219,59,"Icelandic","English","Elín setti tvo litla lykla í efstu skúffuna. Hún skildi stóra lykilinn eftir við norðurinnganginn og bað mig að sækja hann fyrir hádegi."),
    Case(1220,60,"English","Welsh","The western bridge is open until noon, but the eastern bridge is closed. Please return the two borrowed bicycles to the shop before Friday."),
    Case(1203,27,"Bengali","English","বিদ্যুৎ বন্ধ করার আগে নিচের তাক থেকে দুটি কাঁচের বোতল সরিয়ে নিন। লাল ঢাকনাটি খুলবেন না যতক্ষণ না পরীক্ষক ফিরে আসেন।"),
    Case(1204,28,"Urdu","English","دو چھوٹے ڈبے اوپر والی الماری میں رکھ دیں۔ بڑے ڈبے کو جمعرات کی صبح تک نہ کھولیں، کیونکہ اس کی مہر ابھی چیک نہیں ہوئی۔"),
    Case(1205,29,"English","Tamil","The librarian has lent three books to Mira. Return the oldest one on Thursday, but keep the other two until the following Monday."),
    Case(1195,30,"Telugu","English","బుధవారం ఉదయం వరకు పాత తలుపును మూయవద్దు. రెండు చిన్న తాళాలను పై అరలో పెట్టి, పెద్ద తాళాన్ని కార్యాలయానికి తీసుకెళ్లండి."),
    Case(1196,31,"Kannada","English","ಮೂರು ಚಿಕ್ಕ ಬಾಟಲಿಗಳನ್ನು ಕೆಳಗಿನ ಕಪಾಟಿನಲ್ಲಿ ಇಡಿ. ದೊಡ್ಡ ಬಾಟಲಿಯನ್ನು ಶುಕ್ರವಾರದ ಬೆಳಿಗ್ಗೆ ತನಕ ತೆರೆಯಬೇಡಿ."),
    Case(1197,32,"Malayalam","English","നാളെ രാവിലെ എട്ടിന് മുമ്പ് രണ്ടു ചെറിയ പെട്ടികൾ ഓഫീസിൽ എത്തിക്കണം. വലിയ പെട്ടി വെള്ളിയാഴ്ച വരെ തുറക്കരുത്."),
    Case(1183,33,"Marathi","English","लाल डबा वरच्या कपाटात ठेवू नका. दोन लहान बाटल्या उद्या सकाळी आठच्या आधी कार्यालयात पोहोचवा."),
    Case(1184,34,"Gujarati","English","બે નાની ચાવીઓ ઉપરના ખાનામાં મૂકો. મોટી ચાવી સોમવારની સવાર સુધી કોઈને આપશો નહીં."),
    Case(1185,35,"Punjabi","English","ਤਿੰਨ ਛੋਟੀਆਂ ਕਿਤਾਬਾਂ ਹੇਠਲੇ ਖਾਨੇ ਵਿੱਚ ਰੱਖੋ। ਵੱਡੀ ਕਿਤਾਬ ਸ਼ੁੱਕਰਵਾਰ ਸਵੇਰ ਤੱਕ ਕਿਸੇ ਨੂੰ ਨਾ ਦਿਓ।"),
    Case(1186,36,"Nepali","English","साना तीनवटा बाकस माथिल्लो दराजमा राख्नुहोस्। ठूलो बाकस बिहीबार बिहानसम्म नखोल्नुहोस्।"),
    Case(1187,37,"Sinhala","English","කුඩා පෙට්ටි දෙක ඉහළ රාක්කයේ තබන්න. විශාල පෙට්ටිය සිකුරාදා උදෑසන වන තුරු විවෘත නොකරන්න."),
    Case(1188,38,"Burmese","English","အပြာရောင်သော့နှစ်ချောင်းကို အပေါ်ဘက်အံဆွဲထဲတွင် ထားပါ။ တံခါးကြီးကို သောကြာနေ့မနက်အထိ မဖွင့်ပါနှင့်။"),
    Case(1189,39,"Khmer","English","សូមដាក់ប្រអប់តូចពីរនៅលើធ្នើខាងលើ។ កុំបើកប្រអប់ធំរហូតដល់ព្រឹកថ្ងៃសុក្រ។"),
)
