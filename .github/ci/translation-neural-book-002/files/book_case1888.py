"""New source-only three-chapter French book, synthetic, exact anchors."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Passage:
    anchor:str
    source:str
def corpus():
    return [
        Passage('C1','Chapitre un : La boussole'),
        Passage('C1-P01',"Élise découvrit la boussole de son frère aîné sous la quatrième marche. L'aiguille était tordue, mais le boîtier était intact."),
        Passage('C1-P02',"Elle demanda à Hugo de ne pas franchir le pont avant midi. Il devait conserver les trois clés dans sa poche et non les donner au marchand."),
        Passage('C1-P03',"Le sentier de droite était bloqué par un arbre tombé. Élise suivit la rive gauche de la rivière malgré la pluie."),
        Passage('C2',"Chapitre deux : Le registre"),
        Passage('C2-P01',"Dans le registre, Hugo trouva une entrée datée du 23 novembre 1873. Il recopia la date sans modifier le texte."),
        Passage('C2-P02',"La gardienne, Inès, leur montra six boîtes. Seules les deux boîtes rouges contenaient des documents anciens."),
        Passage('C2-P03',"Inès les autorisa à lire les documents, mais pas à les emporter. Hugo lui promit de restituer la boussole le lendemain après-midi."),
        Passage('C3',"Chapitre trois : La plaque"),
        Passage('C3-P01',"À midi, Élise et Hugo retrouvèrent le pont. Une corde avait été remplacée, mais les trois planches cassées étaient encore là."),
        Passage('C3-P02',"Sur la plaque, un mot était effacé : [illegible]. Élise refusa d'en inventer le sens."),
        Passage('C3-P03',"Hugo rendit enfin les trois clés au frère aîné d'Élise. Celui-ci lui proposa une place à table et lui demanda de rester jusqu'au soir."),
    ]

def write_sources(root):
    """Three chapters, three actual indexed formats; only source fields included."""
    from pathlib import Path
    from xml.sax.saxutils import escape
    from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
    root=Path(root);paths=[]
    parts=corpus()
    chapter=lambda c:[x.source for x in parts if x.anchor==f'C{c}' or x.anchor.startswith(f'C{c}-')]
    p=root/'01-Boussole.txt';p.write_text('\n'.join(chapter(1)),encoding='utf8');paths.append(p)
    p=root/'02-Registre.docx'
    doc='''<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'''+''.join('<w:p><w:r><w:t xml:space="preserve">'+escape(s)+'</w:t></w:r></w:p>' for s in chapter(2))+'<w:sectPr/></w:body></w:document>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        z.writestr('_rels/.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        z.writestr('word/document.xml',doc)
    paths.append(p)
    p=root/'03-Plaque.epub'
    chapter_xml='''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" lang="fr"><head><title>Plaque</title></head><body>'''+''.join('<p>'+escape(s)+'</p>' for s in chapter(3))+'</body></html>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('mimetype','application/epub+zip',compress_type=ZIP_STORED)
        z.writestr('META-INF/container.xml','''<?xml version="1.0" encoding="UTF-8"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>''')
        z.writestr('OEBPS/content.opf','''<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="unique-id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="unique-id">urn:uuid:d7b81f39-080f-45bb-93c1-d4e7b02ecb35</dc:identifier><dc:title>La plaque du pont</dc:title><dc:language>fr</dc:language><meta property="dcterms:modified">2026-12-27T00:00:00Z</meta></metadata><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest><spine><itemref idref="c"/></spine></package>''')
        z.writestr('OEBPS/chapter.xhtml',chapter_xml)
        z.writestr('OEBPS/nav.xhtml','''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="chapter.xhtml">Plaque</a></li></ol></nav></body></html>''')
    paths.append(p)
    return tuple(paths)
