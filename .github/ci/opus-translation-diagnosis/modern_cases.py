"""Held-out owned modern-language acceptance fixtures.
Expected facts are evaluator-only; never include them in a translation prompt.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Case:
    id: int
    source_language: str
    target: str
    source: str
    reference: str
    facts: tuple[str,...]

CASES=(
 Case(1,'English','French','Mara leaves three copper keys in the chest before walking to the harbour alone. The captain closes the north gate, not the south gate.',
      'Mara laisse trois clés en cuivre dans le coffre avant de se rendre seule au port à pied. Le capitaine ferme la porte nord, pas la porte sud.',
      ('Mara leaves three physical copper keys inside a chest, not a body part or abandons the chest','She then walks alone to the harbour; feminine agreement','Captain closes north gate, explicitly not south gate')),
 Case(2,'Italian','French','Ada porta due monete alla scuola. Il maestro non apre la finestra occidentale; mette le monete nel cassetto e chiama Nereo.',
      "Ada apporte deux pièces de monnaie à l’école. Le maître n’ouvre pas la fenêtre ouest ; il met les pièces dans le tiroir et appelle Nereo.",
      ('Ada brings two physical coins to school','Male teacher does not open west window','Teacher puts coins in drawer and calls Nereo')),
 Case(3,'French','English',"Luc n'a prêté que deux livres à Émile. Il n'en a vendu aucun et reviendra demain à l'aube.",
      'Luc lent only two books to Émile. He sold none of them and will return tomorrow at dawn.',
      ('Luc lent only two books to Émile','He sold none of the books','He will return tomorrow at dawn')),
 Case(4,'Spanish','English','Inés dejó tres llaves debajo del banco, no encima. Después volvió sola a casa.',
      'Inés left three keys beneath the bench, not on top of it. Then she returned home alone.',
      ('Inés left exactly three keys beneath bench, not on top','She returned home alone afterwards')),
 Case(5,'English','Spanish','Could you please wait outside, Dr. Ramos? Lina said she would return after sunrise, not before.',
      '¿Podría esperar fuera, por favor, Dr. Ramos? Lina dijo que volvería después del amanecer, no antes.',
      ('Polite request to Dr. Ramos to wait outside','Lina said she would return after sunrise, explicitly not before')),
 Case(6,'German','English','Am Abend schließt Marta das Tor ab, weil der Wind stärker wird. Sie gibt dem Kind den Schlüssel, aber nicht dem Händler.',
      'In the evening Marta locks the gate because the wind is getting stronger. She gives the key to the child, but not to the merchant.',
      ('Marta locks gate in evening because wind gets stronger','She gives key to child, explicitly not merchant')),
 Case(7,'English','German','Set the pressure to 2.5 bar. Do not exceed 40 °C. Wait ten minutes before opening the valve.',
      'Stellen Sie den Druck auf 2,5 bar ein. Überschreiten Sie 40 °C nicht. Warten Sie zehn Minuten, bevor Sie das Ventil öffnen.',
      ('Set pressure to 2.5 bar','Do not exceed 40 degrees Celsius','Wait ten minutes before opening valve')),
 Case(8,'Portuguese','English','A irmã de Rui guardou as quatro cartas na caixa azul. Amanhã ela entregará apenas uma ao médico.',
      'Rui’s sister stored the four letters in the blue box. Tomorrow she will deliver only one to the doctor.',
      ('Rui’s sister kept four letters in blue box','Tomorrow she will deliver only one to doctor')),
 Case(9,'Dutch','English','De kinderen liepen langs de rivier, maar staken de brug niet over. Ze kwamen vóór zonsondergang thuis.',
      'The children walked along the river but did not cross the bridge. They arrived home before sunset.',
      ('Children walked along river but did not cross bridge','They arrived home before sunset')),
 Case(10,'Russian','English','Анна дала Павлу три книги, но не отдала карту. Он вернул книги вечером.',
      'Anna gave Pavel three books but did not give him the map. He returned the books in the evening.',
      ('Anna gave Pavel exactly three books but did not give map','Pavel returned books in evening')),
 Case(11,'Modern Greek','English','Η Μαρία άνοιξε το παράθυρο, αλλά δεν άνοιξε την πόρτα. Αύριο θα επιστρέψει.',
      'Maria opened the window, but did not open the door. She will return tomorrow.',
      ('Maria opened window, explicitly not door','She will return tomorrow')),
 Case(12,'Arabic','English','وضعت سلمى ثلاثة كتب على الطاولة، ولم تفتح الباب الشرقي.',
      'Salma placed three books on the table and did not open the eastern door.',
      ('Salma placed three books on table','She did not open eastern door')),
 Case(13,'Hebrew','English','רות הניחה שני ספרים על השולחן ולא פתחה את הדלת.',
      'Ruth placed two books on the table and did not open the door.',
      ('Ruth placed two books on table','She did not open door')),
 Case(14,'Mandarin Chinese','English','李明把三本书放在桌上，但没有打开窗户。明天他会回来。',
      'Li Ming placed three books on the table but did not open the window. He will return tomorrow.',
      ('Li Ming put three books on table, did not open window','He will return tomorrow')),
 Case(15,'Japanese','English','昨日、駅で友達に会いました。切符を二枚買いましたが、電車には乗りませんでした。',
      'Yesterday I met a friend at the station. I bought two tickets, but did not board the train.',
      ('Yesterday speaker met a friend at station','Bought two tickets, did not board train','No invented specific identity or gender; natural first-person rendering is acceptable')),
)
