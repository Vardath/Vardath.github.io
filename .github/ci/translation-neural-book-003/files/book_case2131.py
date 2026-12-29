"""New source-only three-chapter French book, synthetic, exact anchors."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Passage:
    anchor:str
    source:str
def corpus():
    return [
        Passage("C1","Chapitre un : La lanterne"),
        Passage("C1-P01","Mireille trouva la lanterne de son oncle dans le second tiroir. Le verre était fendu, mais la poignée de cuivre n'avait pas été endommagée."),
        Passage("C1-P02","Elle pria Bastien d'attendre le retour du garde avant d'ouvrir la grille. Il devait garder les quatre billets, et non les remettre au conducteur."),
        Passage("C1-P03","Le chemin du nord était inondé. Mireille prit plutôt le sentier à l'ouest du moulin."),
        Passage("C2","Chapitre deux : Les archives"),
        Passage("C2-P01","Bastien releva dans les archives une note datée du 17 février 1906. Il recopia le numéro de dossier sans changer la date."),
        Passage("C2-P02","La conservatrice, Yasmine, leur présenta cinq enveloppes. Seules les trois enveloppes bleues étaient scellées."),
        Passage("C2-P03","Yasmine les laissa photographier les pages sans les retirer de la reliure. Bastien promit de rapporter la lanterne avant mardi matin."),
        Passage("C3","Chapitre trois : La carte"),
        Passage("C3-P01","Au crépuscule, Mireille et Bastien revinrent au moulin. Deux fenêtres avaient été réparées, mais la porte restait fermée."),
        Passage("C3-P02","Sur la carte, une inscription était incomplète : [illegible]. Mireille ne voulut pas deviner le mot manquant."),
        Passage("C3-P03","Bastien rendit les quatre billets à l'oncle de Mireille. Celui-ci leur offrit du thé et leur demanda de rester jusqu'à la fin de l'orage."),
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
    p=root/'02-Archives.docx'
    doc='''<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'''+''.join('<w:p><w:r><w:t xml:space="preserve">'+escape(s)+'</w:t></w:r></w:p>' for s in chapter(2))+'<w:sectPr/></w:body></w:document>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        z.writestr('_rels/.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        z.writestr('word/document.xml',doc)
    paths.append(p)
    p=root/'03-Carte.epub'
    chapter_xml='''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" lang="fr"><head><title>Carte</title></head><body>'''+''.join('<p>'+escape(s)+'</p>' for s in chapter(3))+'</body></html>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('mimetype','application/epub+zip',compress_type=ZIP_STORED)
        z.writestr('META-INF/container.xml','''<?xml version="1.0" encoding="UTF-8"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>''')
        z.writestr('OEBPS/content.opf','''<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="unique-id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="unique-id">urn:uuid:9a461f49-d493-43ca-810f-8052a745996e</dc:identifier><dc:title>La carte du moulin</dc:title><dc:language>fr</dc:language><meta property="dcterms:modified">2026-12-27T00:00:00Z</meta></metadata><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest><spine><itemref idref="c"/></spine></package>''')
        z.writestr('OEBPS/chapter.xhtml',chapter_xml)
        z.writestr('OEBPS/nav.xhtml','''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="chapter.xhtml">Carte</a></li></ol></nav></body></html>''')
    paths.append(p)
    return tuple(paths)
