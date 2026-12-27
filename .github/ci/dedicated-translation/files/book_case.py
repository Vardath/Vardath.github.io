"""Owned long-form Spanish book; reference stays evaluator-side.
Every entry has its own anchor, facts, and independently written English counterpart.
Chapter subjects, event verbs, objects, owners, destinations and negation vary.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Passage:
    anchor:str
    spanish:str
    english:str

NAMES=('Mara','Lina','Nora','Ada','Rui','Ramos','Luc','Inés','Elena','Pablo','Tomas','Rosa')
PLACES=(
 ('el puerto','the harbour'),('la biblioteca','the library'),('la estación','the station'),
 ('el mercado','the market'),('la escuela','the school'),('el jardín','the garden'),
 ('el taller','the workshop'),('el almacén','the warehouse'),('la cocina','the kitchen'),
 ('el hospital','the hospital'),('el puente','the bridge'),('el molino','the mill'),
)
OBJECTS=(
 ('llaves de cobre','copper keys'),('libros azules','blue books'),('botellas verdes','green bottles'),
 ('cartas de papel','paper letters'),('velas blancas','white candles'),('cajas pequeñas','small boxes'),
 ('manzanas rojas','red apples'),('monedas de plata','silver coins'),('mapas antiguos','old maps'),
 ('lámparas amarillas','yellow lamps'),('vasos de vidrio','glass cups'),('sacos de arroz','bags of rice'),
)
TIMES=(
 ('antes del amanecer','before sunrise'),('después del almuerzo','after lunch'),
 ('al mediodía','at noon'),('antes del anochecer','before dusk'),
 ('al caer la noche','at nightfall'),('a primera hora de la mañana','early in the morning'),
)
CHAPTERS=(
 ('Capítulo uno: Registro de llegadas','Chapter one: Arrival register'),
 ('Capítulo dos: Diario de reparaciones','Chapter two: Repair journal'),
 ('Capítulo tres: Cartas y despedidas','Chapter three: Letters and farewells'),
)

def corpus():
    result=[]
    for chapter,(es_title,en_title) in enumerate(CHAPTERS,1):
        result.append(Passage(f'C{chapter}',es_title,en_title))
        for i in range(1,27):
            anchor=f'C{chapter}-P{i:02}'
            name=NAMES[(i+2*chapter)%len(NAMES)]
            other=NAMES[(i+2*chapter+5)%len(NAMES)]
            place,place_en=PLACES[(i*5+chapter)%len(PLACES)]
            arrival='al '+place[3:] if place.startswith('el ') else 'a '+place
            item,item_en=OBJECTS[(i*7+chapter*3)%len(OBJECTS)]
            time,time_en=TIMES[(i+chapter)%len(TIMES)]
            quantity=3+i+chapter
            number=100*chapter+i
            if chapter==1:
                es=(f'{anchor}: {name} llegó {arrival} {time} con {quantity} {item}. '
                    f'{other} escribió el número {number} en el registro, pero no abrió la puerta norte. '
                    'La lluvia había terminado. El visitante pidió agua, no comida. La conversación fue tranquila, y nadie salió antes de que llegara el mensajero.')
                en=(f'{anchor}: {name} arrived at {place_en} {time_en} with {quantity} {item_en}. '
                    f'{other} wrote the number {number} in the register but did not open the northern door. '
                    'The rain had ended. The visitor asked for water, not food. The conversation was calm, and nobody left before the messenger arrived.')
            elif chapter==2:
                pressure=round(1.1+i/10,1)
                es=(f'{anchor}: {name} recibió {quantity} {item} para la reparación en {place}. '
                    f'{other} anotó una presión de {pressure:.1f} bar y una temperatura de {number-190} °C. '
                    f'La tarea debía terminar {time}; nadie debía cambiar la válvula antes de apagar la bomba. '
                    'El equipo dejó constancia de la avería, no de un accidente.')
                en=(f'{anchor}: {name} received {quantity} {item_en} for the repair at {place_en}. '
                    f'{other} recorded a pressure of {pressure:.1f} bar and a temperature of {number-190} °C. '
                    f'The task had to finish {time_en}; no one was to change the valve before turning off the pump. '
                    'The team recorded the malfunction, not an accident.')
            else:
                es=(f'{anchor}: «Te esperaré en {place} {time}», escribió {name} a {other}. '
                    f'La carta mencionaba {quantity} {item}, pero no prometía hacer la entrega. '
                    f'En la nota al pie, el número {number} indicaba la fecha de registro, no una cantidad. '
                    'Al recordar la despedida, el remitente sonrió y guardó la carta original.')
                en=(f'{anchor}: “I will wait for you at {place_en} {time_en},” {name} wrote to {other}. '
                    f'The letter mentioned {quantity} {item_en} but did not promise to deliver them. '
                    f'In the footnote, the number {number} indicated the registration date, not a quantity. '
                    'Remembering the farewell, the sender smiled and kept the original letter.')
            result.append(Passage(anchor,es,en))
        if chapter==2:
            result.append(Passage('C2-GAP','C2-GAP: La firma dice [illegible]. No se conoce el nombre.',
                                  'C2-GAP: The signature says [illegible]. The name is not known.'))
    return tuple(result)

if __name__=='__main__':
    p=corpus()
    count=sum(len(row.spanish.split()) for row in p)
    assert len(p)==82 and count>=4000 and len({x.anchor for x in p})==len(p)
    print(len(p),'passages;',count,'Spanish words')

def write_sources(root):
    """Three chapters, three actual indexed formats; only source fields included."""
    from pathlib import Path
    from xml.sax.saxutils import escape
    from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
    root=Path(root);paths=[]
    parts=corpus()
    chapter=lambda c:[x.spanish for x in parts if x.anchor==f'C{c}' or x.anchor.startswith(f'C{c}-')]
    p=root/'01-Registro.txt';p.write_text('\n'.join(chapter(1)),encoding='utf8');paths.append(p)
    p=root/'02-Diario.docx'
    doc='''<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'''+''.join('<w:p><w:r><w:t xml:space="preserve">'+escape(s)+'</w:t></w:r></w:p>' for s in chapter(2))+'<w:sectPr/></w:body></w:document>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        z.writestr('_rels/.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        z.writestr('word/document.xml',doc)
    paths.append(p)
    p=root/'03-Cartas.epub'
    chapter_xml='''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" lang="es"><head><title>Cartas</title></head><body>'''+''.join('<p>'+escape(s)+'</p>' for s in chapter(3))+'</body></html>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('mimetype','application/epub+zip',compress_type=ZIP_STORED)
        z.writestr('META-INF/container.xml','''<?xml version="1.0" encoding="UTF-8"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>''')
        z.writestr('OEBPS/content.opf','''<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="unique-id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="unique-id">urn:uuid:41282111-4f76-4ad1-8238-0de22131c111</dc:identifier><dc:title>Cartas y despedidas</dc:title><dc:language>es</dc:language><meta property="dcterms:modified">2026-12-27T00:00:00Z</meta></metadata><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest><spine><itemref idref="c"/></spine></package>''')
        z.writestr('OEBPS/chapter.xhtml',chapter_xml)
        z.writestr('OEBPS/nav.xhtml','''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="chapter.xhtml">Cartas</a></li></ol></nav></body></html>''')
    paths.append(p)
    return tuple(paths)
