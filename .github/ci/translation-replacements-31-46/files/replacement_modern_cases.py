from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
CASES=(
    Case(37,6,'German','English','Die Ärztin hat dem Patienten zweimal erklärt, dass er die verschriebene Salbe nicht auf offene Wunden auftragen soll. Am Donnerstag will sie ihn erneut untersuchen.'),
    Case(38,7,'English','German','Please deliver the two unopened parcels to the reception desk before noon. If the office is closed, leave both parcels with the caretaker, not at the back door.'),
    Case(39,8,'Portuguese','English','Às oito da manhã, João enviou uma mensagem à irmã para avisar que chegaria tarde. A reunião não foi cancelada; foi adiada para a próxima segunda-feira.'),
    Case(40,9,'Dutch','English','Hoewel de winkel al gesloten was, wachtte de eigenaar nog tien minuten op de bezorger. Hij heeft het pakket niet aangenomen, omdat het adres verkeerd was.'),
    Case(41,10,'Russian','English','Сотрудники музея обнаружили старую рукопись в закрытом шкафу и передали её специалисту для исследования. Эксперт объяснил, что повреждённые страницы нельзя восстановить без дополнительных снимков.'),
    Case(42,12,'Arabic','English','أرسلت مريم نسختين من المخطوط إلى أمين المكتبة قبل حلول المساء. لم ترسل النسخة الثالثة لأن بعض صفحاتها كانت مفقودة.'),
    Case(43,13,'Hebrew','English','החוקרת מצאה שבעה מכתבים ישנים בתוך המגירה, אך לא פתחה את המעטפה החתומה. ביום רביעי היא תמסור את המכתבים לארכיון העירוני.'),
    Case(44,14,'Mandarin Chinese','English','张老师已经把会议记录发给了所有参加会议的人，但是没有发送那份尚未完成的报告。她说明天上午会把修改后的报告交给办公室负责人，请大家暂时不要转发旧版本。'),
    Case(45, 1, 'English', 'French', 'Before leaving the workshop, Élodie wrapped the two fragile bowls in a blue cloth. She did not put them in the wooden crate because its lid was broken.'),
    Case(46, 2, 'Italian', 'French', 'Giovanni ha lasciato quattro chiavi sul tavolo della cucina prima di andare alla stazione. Lucia ha trovato soltanto tre chiavi; non ha telefonato a Giovanni perché era ancora in viaggio.'),
)
