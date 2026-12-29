"""New source-only three-chapter French book, synthetic, exact anchors."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Passage:
    anchor:str
    source:str
def corpus():
    return [
        Passage('C1', 'Chapitre un : Le coffret'),
        Passage('C1-P01', 'Élise trouva le coffret de sa grand-mère derrière la quatrième étagère. Le fermoir de cuivre était cassé, mais les lettres étaient intactes.'),
        Passage('C1-P02', 'Elle demanda à Marc de ne pas ouvrir les cinq sacs avant le retour du gardien. Il devait remettre le plus lourd à Élise, et non au facteur.'),
        Passage('C1-P03', 'Le chemin du nord était fermé aux vélos. Élise traversa le canal à pied par la passerelle de bois.'),
        Passage('C2', 'Chapitre deux : Le plan'),
        Passage('C2-P01', 'Marc découvrit un plan daté du 17 septembre 1923. Il recopia les quatre noms sans changer leur orthographe.'),
        Passage('C2-P02', "Le gardien, Louis, leur montra sept pièces. Les trois pièces d'argent portaient le même symbole, tandis que les autres étaient en cuivre."),
        Passage('C2-P03', "Louis autorisa Élise à photographier le plan sans emporter l'original. Élise promit de rendre le coffret lundi avant dix heures."),
        Passage('C3', 'Chapitre trois : La porte'),
        Passage('C3-P01', 'Au crépuscule, Marc rejoignit Élise près du canal. Le bâtiment avait quatre fenêtres, dont deux seulement étaient ouvertes.'),
        Passage('C3-P02', "La plaque portait l'inscription suivante : [illegible]. Élise laissa cette partie vide au lieu d'inventer un mot."),
        Passage('C3-P03', 'Marc rapporta les cinq sacs au gardien. Il leur servit du thé et leur demanda de partir seulement après le brouillard.'),
    ]

def write_sources(root):
    """Three chapters, three actual indexed formats; only source fields included."""
    from pathlib import Path
    from xml.sax.saxutils import escape
    from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
    root=Path(root);paths=[]
    parts=corpus()
    chapter=lambda c:[x.source for x in parts if x.anchor==f'C{c}' or x.anchor.startswith(f'C{c}-')]
    p=root/'01-Carnet.txt';p.write_text('\n'.join(chapter(1)),encoding='utf8');paths.append(p)
    p=root/'02-Registre.docx'
    doc='''<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'''+''.join('<w:p><w:r><w:t xml:space="preserve">'+escape(s)+'</w:t></w:r></w:p>' for s in chapter(2))+'<w:sectPr/></w:body></w:document>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        z.writestr('_rels/.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        z.writestr('word/document.xml',doc)
    paths.append(p)
    p=root/'03-Fenetre.epub'
    chapter_xml='''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" lang="fr"><head><title>Fenêtre</title></head><body>'''+''.join('<p>'+escape(s)+'</p>' for s in chapter(3))+'</body></html>'
    with ZipFile(p,'w',ZIP_DEFLATED) as z:
        z.writestr('mimetype','application/epub+zip',compress_type=ZIP_STORED)
        z.writestr('META-INF/container.xml','''<?xml version="1.0" encoding="UTF-8"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>''')
        z.writestr('OEBPS/content.opf','''<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="unique-id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="unique-id">urn:uuid:1f1bb1e2-3c4f-41c7-9b65-9b77435a9113</dc:identifier><dc:title>La fenêtre du pavillon</dc:title><dc:language>fr</dc:language><meta property="dcterms:modified">2026-12-29T00:00:00Z</meta></metadata><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest><spine><itemref idref="c"/></spine></package>''')
        z.writestr('OEBPS/chapter.xhtml',chapter_xml)
        z.writestr('OEBPS/nav.xhtml','''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="chapter.xhtml">Fenêtre</a></li></ol></nav></body></html>''')
    paths.append(p)
    return tuple(paths)
