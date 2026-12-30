"""MTAAC/CDLI Sumerian morphology and lexical attestations (CC0).

The corpus distinguishes manually annotated texts, projected ETCSRI
annotations, and unannotated transcriptions. An unannotated word supplies
no gloss or morphology. Attested segmentation is not a novel translation.
"""
from contextlib import closing
import json
import re
import tarfile
import unicodedata
import zlib

NAME = 'mtaac-sumerian'
LANGS = {'sux', 'sumerian'}
_GROUPS = {'to_dict': 'MTAAC manual annotation',
           'external': 'ETCSRI projected annotation',
           'to_annotate': 'unannotated CDLI transcription'}
_COLUMNS = ('line_token_id', 'surface', 'segmentation', 'xpostag',
            'head', 'dependency_relation', 'misc')

def exact(value):
    return unicodedata.normalize('NFC', value).strip()

def entries(path):
    # The complete source archive is preserved and pinned by its digest.
    # Never extract anything or run its contents.
    with tarfile.open(path, 'r:gz') as archive:
        for member in archive:
            parts = member.name.split('/')
            if not member.isfile() or len(parts) != 4 or parts[1] != 'morph' or parts[2] not in _GROUPS or not parts[3].endswith('.conll'):
                continue
            group = parts[2]
            data = archive.extractfile(member).read().decode('utf-8-sig')
            comments = []
            text_id = parts[3].removesuffix('.conll')
            for line in data.splitlines():
                if line.startswith('#'):
                    comments.append(line)
                    if line.startswith('#new_text='):
                        text_id = line.split('=', 1)[1].strip()
                    continue
                if not line.strip():
                    continue
                values = line.split('\t')
                record = {k: v for k, v in zip(_COLUMNS, values)}
                record.update(text_id=text_id, source_file='/'.join(parts[1:]),
                              annotation_origin=_GROUPS[group], source_comments=comments.copy())
                if len(values) > len(_COLUMNS):
                    record['additional_columns'] = values[len(_COLUMNS):]
                surface = exact(record.get('surface', ''))
                segm = record.get('segmentation', '')
                xpos = record.get('xpostag', '')
                annotated = group != 'to_annotate' and segm not in ('', '_') and xpos not in ('', '_')
                record['has_morphology'] = annotated
                # Source glosses in brackets are often homonym identifiers.
                # Never turn these automatically into authoritative meanings.
                priority = 0 if group == 'to_dict' else 2 if group == 'external' else 4
                terms = [('mtaac:surface:'+surface, priority)] if surface else []
                if annotated:
                    # The publisher's bracketed groups may contain numeric
                    # sense IDs or grammatical elisions, not a gloss.
                    # Do not split a proper name at an internal hyphen.
                    if xpos.split('.',1)[0] in {'PN','DN','SN','RN','GN','TN','MN','ON','EN','LN','WN','FN','AN','CN'}:
                        candidate = segm.split('[',1)[0]
                        if candidate:terms.append(('mtaac:lemma:'+exact(candidate), priority+1))
                    else:
                        terms.extend(('mtaac:lemma:'+exact(m.group(1)), priority+1)
                                     for m in re.finditer(r'([^\s\[\]-]+)\[[^\]]+\]', segm))

                terms = list(dict.fromkeys(terms))
                detail = {'glosses': [], 'grammar_only': True,
                          'entry_language': 'sux', 'annotation_origin': _GROUPS[group],
                          'has_morphology': annotated, 'mentions': terms}
                yield text_id+':'+values[0], set(), detail, json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode('utf8')

def lookup(term, root, limit=12):
    from .translation_reference_classical import _open, sources
    spec = sources().get(NAME)
    if not spec or not isinstance(term, str) or not 0 < len(term) <= 512:return []
    db = _open(NAME, root)
    if db is None:return []
    term = exact(term)
    hits, seen = [], set()
    cap = max(1, min(30, limit))
    with closing(db):
        for field in ('surface', 'lemma'):
            for raw, in db.execute(
                'SELECT e.raw FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY m.rank,e.id',
                ('mtaac:'+field+':'+term,)):
                record = json.loads(zlib.decompress(raw))
                if not record['has_morphology']:continue
                identity = (record['annotation_origin'], record.get('surface'), record.get('segmentation'), record.get('xpostag'))
                if identity in seen:continue
                seen.add(identity)
                record.update(match_field=field, license=spec['license'], revision=spec['revision'], citation=spec['citation'])
                hits.append(record)
                if len(hits) >= cap:return hits
    return hits

def hint(language, text, root, max_chars=1200):
    if language.strip().casefold() not in LANGS or max_chars < 320:return ''
    prefix = (' MTAAC/CDLI Sumerian grammatical attestations (CC0; manual or '
              'ETCSRI-projected annotations distinguished; bracketed numbers may '
              'be homonym IDs; not a verified translation): ')
    rows = []
    terms = list(dict.fromkeys([text.strip(), *text.split()][:31]))
    groups = [lookup(term, root, limit=4) for term in terms]
    # Give each distinct form a chance before spending the budget on
    # additional alternatives for very frequent terms.
    for alternative in range(4):
        for records in groups:
            if alternative >= len(records):continue
            record = records[alternative]
            row = {k: record[k] for k in ('text_id','line_token_id','surface','segmentation','xpostag','annotation_origin','match_field') if k in record}
            if row not in rows and len(prefix+json.dumps(rows+[row],ensure_ascii=False,separators=(',',':'))) <= max_chars:
                rows.append(row)
        if len(rows) >= 6:break
    return prefix+json.dumps(rows,ensure_ascii=False,separators=(',',':'))+' ' if rows else ''
