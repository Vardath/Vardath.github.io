from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
CASES=(
    Case(1061, 61, "French", "German", "Le technicien a remplacé uniquement la petite vanne. Laissez la grande ouverte jusqu'à demain matin, même si la pression augmente."),
    Case(1062, 62, "German", "Spanish", "Mara fährt am Dienstag nicht nach Köln, sondern nach Bonn. Sie muss den grünen Koffer vor sechs Uhr am Bahnhof abholen."),
    Case(1063, 63, "Spanish", "French", "Aunque el museo abre a las diez, los estudiantes deben esperar fuera hasta que llegue la guía. No dejen sus mochilas en el pasillo."),
    Case(1064, 64, "English", "Portuguese (Brazil)", "Please ask Ana to take the bus to the city centre and bring her mobile phone. The registration form needs her postal code, not her street number."),
    Case(1065, 65, "English", "Portuguese (Portugal)", "The driver left the spare car keys in the flat beside the lift. Call Miguel on his mobile before collecting them."),
    Case(1066, 66, "Italian", "German", "Nessuno ha autorizzato la consegna dei sei pacchi. Lascia quelli piccoli nella stanza a nord, ma riporta quello più grande al negozio."),
    Case(1067, 67, "Dutch", "French", "Als de blauwe lamp knippert, moet Noor eerst de stekker uit het stopcontact trekken. Sluit het apparaat pas aan nadat de kabel is vervangen."),
    Case(1068, 68, "Russian", "Spanish", "Ольга купила четыре билета, но один из них вернула. Остальные действительны только до воскресенья включительно."),
    Case(1069, 69, "Japanese", "French", "田中さんは午後二時に駅に着く予定です。雨が降っていたら、東口ではなく西口で待っていてください。"),
    Case(1070, 70, "Chinese", "German", "周五的会议没有取消，只是推迟到下午四点。请不要把旧议程发给王经理。"),
    Case(1071, 71, "Arabic", "French", "طلبت ليلى من أخيها أن يحتفظ بنسخة واحدة من العقد في المكتب. يجب إرسال النسختين الأخريين قبل مساء الخميس."),
    Case(1072, 72, "Modern Greek", "Italian", "Ο Νίκος θα φέρει τα δύο μικρά κουτιά αύριο το πρωί. Το μεγάλο κουτί πρέπει να μείνει στο κατάστημα μέχρι την Παρασκευή."),
    Case(1163, 22, "Vietnamese", "English", "Nếu đèn báo vẫn nhấp nháy, hãy ngắt điện máy trước khi tháo tấm phía sau. Đợi ít nhất mười lăm phút rồi mới chạm vào dây cáp."),
    Case(1164, 23, "English", "Thai", "The eastern gate remains locked until Wednesday morning. Workers must enter through the side door beside the warehouse, not the main entrance."),
)
