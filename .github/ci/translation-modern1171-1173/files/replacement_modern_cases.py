from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
CASES=(
    Case(1171,24,"Indonesian","English","Sebelum membuka pintu ruang mesin, pastikan semua pekerja sudah berada di luar. Jangan pindahkan tabung biru hingga pengawas memberikan izin tertulis."),
    Case(1172,25,"English","Malay","The library closes an hour earlier on Saturday. Please return the two borrowed books at the front desk before noon, not in the external collection box."),
    Case(1173,26,"Hindi","English","कृपया यात्रा से पहले हर यात्री का टिकट ध्यान से जाँच लें। जिन लोगों के पास वापसी का टिकट नहीं है, उन्हें बस में चढ़ने की अनुमति नहीं दी जाएगी।"),
)
