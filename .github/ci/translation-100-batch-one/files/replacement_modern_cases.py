from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
CASES=(
    Case(1021, 21, 'English', 'Korean', 'The east entrance is closed until noon. Visitors with a blue ticket may use the north entrance, but must not enter the staff corridor.'),
    Case(1022, 22, 'Vietnamese', 'English', 'Chị Lan đã đặt ba vé tàu cho sáng thứ Sáu, nhưng chuyến đi bị hoãn đến chiều Chủ nhật. Cô ấy chưa yêu cầu hoàn tiền.'),
    Case(1023, 23, 'English', 'Thai', 'The rice farmer stored the seed in a dry room, not in the barn. If it rains tomorrow, she will wait two days before planting.'),
    Case(1024, 24, 'Indonesian', 'English', 'Petugas memeriksa dua pompa di ruang bawah tanah. Pompa kedua tidak rusak, tetapi belum boleh digunakan sebelum katup diganti.'),
    Case(1025, 25, 'English', 'Malay', 'Please leave the signed form at the reception desk before 4 p.m. Keep the original receipt; the office only needs a copy.'),
    Case(1026, 26, 'Hindi', 'English', 'रीना ने अपनी बहन को बताया कि नदी का पुल अभी बंद है। दोनों को शहर पहुँचने के लिए पुरानी सड़क से जाना होगा।'),
    Case(1027, 27, 'English', 'Bengali', 'The doctor will call on Monday, not Wednesday. Bring the previous report and do not change the appointment without calling first.'),
    Case(1028, 28, 'Urdu', 'English', 'علی نے خط میز پر رکھا مگر لفافہ نہیں کھولا۔ اس نے وعدہ کیا کہ وہ کل صبح واپس آئے گا۔'),
    Case(1029, 29, 'English', 'Tamil', 'The village well is open to everyone. During repairs, collect drinking water from the school tank between six and eight in the morning.'),
    Case(1030, 30, 'English', 'Telugu', 'The librarian has ordered twelve new books, including two dictionaries. The dictionaries will arrive next week; the other books are already here.'),
    Case(1031, 31, 'English', 'Kannada', 'The train does not stop at the old station after sunset. Passengers should get off at the next station and take the bus.'),
    Case(1032, 32, 'English', 'Malayalam', 'The boat carried five passengers and one guide. No one was allowed to leave the boat until the guide checked the landing place.'),
)
