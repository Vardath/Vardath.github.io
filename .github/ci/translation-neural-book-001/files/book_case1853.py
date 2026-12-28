"""New source-only three-chapter French book, synthetic, exact anchors."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Passage:
    anchor:str
    source:str
def corpus():
    return [
        Passage('C1', 'Chapitre un : La lanterne'),
        Passage('C1-P01', "Noémie retrouva la lanterne de sa sœur aînée sous la troisième marche. Le verre était intact, mais il ne restait presque plus d'huile."),
        Passage('C1-P02', "Elle demanda à Luc de ne pas quitter le village avant l'aube. Il devait garder les deux lettres dans son sac, et non les remettre au gardien."),
        Passage('C1-P03', "La pluie avait emporté le pont de bois. Noémie emprunta le sentier de gauche malgré le brouillard."),
        Passage('C2', "Chapitre deux : L'archive"),
        Passage('C2-P01', "Au-dessus de la porte, Luc vit une inscription datée du 14 octobre 1892. Il nota la date sans essayer de traduire les signes effacés."),
        Passage('C2-P02', "Une archiviste nommée Adèle leur montra cinq cartes. Seules les deux cartes couvertes de taches bleues représentaient la vallée."),
        Passage('C2-P03', "Adèle leur permit de copier les cartes, mais pas de les emporter. Luc lui promit de rendre le carnet le lendemain matin."),
        Passage('C3', "Chapitre trois : Le retour"),
        Passage('C3-P01', "À l'aube, Noémie et Luc retrouvèrent la maison du gardien. Elle était vide; pourtant, une tasse de thé était encore chaude."),
        Passage('C3-P02', "Le carnet contenait une instruction abîmée : « Tournez [illegible] après la fontaine. » Noémie refusa de deviner la direction."),
        Passage('C3-P03', "Luc remit enfin les deux lettres à la sœur aînée de Noémie. Elle lui offrit une nouvelle mèche pour la lanterne, puis les invita à rester jusqu'au soir."),
    ]
def write_sources(root):
    """Three chapters, three actual indexed formats; only source fields included."""
    from pathlib import Path
    from xml.sax.saxutils import escape
    from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
    root=Path(root);paths=[]
    parts=corpus()
    chapter=lambda c:[x.source for x in parts if x.anchor==f'C{c}' or x.anchor.startswith(f'C{c}-')]
    p=root/'01-Lanterne.txt';p.write_text('\n'.join(chapter(1)),encoding='utf8');paths.append(p)
    p=root/'02-Archive.docx'
    doc='''<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'''+''.join('<w:p><w:r><w:t xml:space="preserve">'+escape(s)+'</w:t></w:r></w:p>' for s in chapter(2))+'<w:sectPr/></w:body></w:document>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        z.writestr('_rels/.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        z.writestr('word/document.xml',doc)
    paths.append(p)
    p=root/'03-Retour.epub'
    chapter_xml='''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" lang="fr"><head><title>Retour</title></head><body>'''+''.join('<p>'+escape(s)+'</p>' for s in chapter(3))+'</body></html>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('mimetype','application/epub+zip',compress_type=ZIP_STORED)
        z.writestr('META-INF/container.xml','''<?xml version="1.0" encoding="UTF-8"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>''')
        z.writestr('OEBPS/content.opf','''<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="unique-id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="unique-id">urn:uuid:41282111-4f76-4ad1-8238-0de22131c111</dc:identifier><dc:title>Retour au village</dc:title><dc:language>fr</dc:language><meta property="dcterms:modified">2026-12-27T00:00:00Z</meta></metadata><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest><spine><itemref idref="c"/></spine></package>''')
        z.writestr('OEBPS/chapter.xhtml',chapter_xml)
        z.writestr('OEBPS/nav.xhtml','''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="chapter.xhtml">Retour</a></li></ol></nav></body></html>''')
    paths.append(p)
    return tuple(paths)
