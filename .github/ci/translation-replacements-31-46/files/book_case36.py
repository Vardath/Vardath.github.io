from dataclasses import dataclass
@dataclass(frozen=True)
class Passage:
    anchor:str
    spanish:str
def corpus():
    return [Passage('C1', 'Capítulo uno: La llave del faro'),
        Passage('C1-P01', 'Al alba, Elisa encontró tres llaves dentro de una caja de madera. No sabía cuál abría la puerta del faro.'),
        Passage('C1-P02', 'Su hermano Mateo llevó el mapa al puerto. En él, la isla del oeste estaba marcada con una estrella roja.'),
        Passage('C1-P03', 'La tormenta había roto dos ventanas, pero la lámpara seguía intacta. Elisa decidió esperar hasta que bajara la marea.'),
        Passage('C1-P04', 'Cuando volvió la calma, una niña le entregó una nota: «No enciendas la luz antes de medianoche».'),
        Passage('C1-P05', 'Elisa guardó la nota en el bolsillo izquierdo y caminó hacia el muelle. La vieja llave de hierro quedó en la caja.'),
        Passage('C2', 'Capítulo dos: El puente de cristal'),
        Passage('C2-P01', 'Mateo cruzó el río por un puente de cristal que brillaba solamente con la luz de la luna. Su bolsa pesaba 4,5 kilos.'),
        Passage('C2-P02', 'La guardiana Amalia le pidió que no tocara las seis campanas. Una estaba rota desde el invierno anterior.'),
        Passage('C2-P03', 'En la torre había una escalera hacia abajo, no hacia arriba. Mateo oyó voces, aunque no vio a nadie.'),
        Passage('C2-P04', 'El reloj se detuvo a las once y cuarto. Amalia explicó que la hora indicaba una fecha antigua y no la duración del viaje.'),
        Passage('C2-P05', 'Al salir, Mateo le devolvió el mapa a Amalia. Ella le prometió que lo esperaría en el lado sur al día siguiente.'),
        Passage('C3', 'Capítulo tres: El regreso'),
        Passage('C3-P01', 'Elisa y Mateo se encontraron junto a la fuente después del atardecer. Él traía dos cartas, pero ninguna llevaba su nombre.'),
        Passage('C3-P02', 'La primera carta decía que la isla se había hundido; la segunda afirmaba lo contrario. No podían ser ciertas las dos.'),
        Passage('C3-P03', 'La última línea del cuaderno estaba dañada: «La entrada a la cueva se abre con [illegible]». No quedaban otras instrucciones.'),
        Passage('C3-P04', 'Decidieron caminar hacia el este. A tres kilómetros encontraron una casa vacía, donde todavía ardía una vela.'),
        Passage('C3-P05', 'Cuando amaneció, Elisa escribió una carta para Amalia. No explicó el misterio, pero le dio las gracias por su paciencia.')]
def write_sources(root):
    """Three chapters, three actual indexed formats; only source fields included."""
    from pathlib import Path
    from xml.sax.saxutils import escape
    from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
    root=Path(root);paths=[]
    parts=corpus()
    chapter=lambda c:[x.spanish for x in parts if x.anchor==f'C{c}' or x.anchor.startswith(f'C{c}-')]
    p=root/'01-Faro.txt';p.write_text('\n'.join(chapter(1)),encoding='utf8');paths.append(p)
    p=root/'02-Puente.docx'
    doc='''<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'''+''.join('<w:p><w:r><w:t xml:space="preserve">'+escape(s)+'</w:t></w:r></w:p>' for s in chapter(2))+'<w:sectPr/></w:body></w:document>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        z.writestr('_rels/.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        z.writestr('word/document.xml',doc)
    paths.append(p)
    p=root/'03-Regreso.epub'
    chapter_xml='''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" lang="es"><head><title>Regreso</title></head><body>'''+''.join('<p>'+escape(s)+'</p>' for s in chapter(3))+'</body></html>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('mimetype','application/epub+zip',compress_type=ZIP_STORED)
        z.writestr('META-INF/container.xml','''<?xml version="1.0" encoding="UTF-8"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>''')
        z.writestr('OEBPS/content.opf','''<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="unique-id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="unique-id">urn:uuid:41282111-4f76-4ad1-8238-0de22131c111</dc:identifier><dc:title>Regreso y despedidas</dc:title><dc:language>es</dc:language><meta property="dcterms:modified">2026-12-27T00:00:00Z</meta></metadata><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest><spine><itemref idref="c"/></spine></package>''')
        z.writestr('OEBPS/chapter.xhtml',chapter_xml)
        z.writestr('OEBPS/nav.xhtml','''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="chapter.xhtml">Regreso</a></li></ol></nav></body></html>''')
    paths.append(p)
    return tuple(paths)
