import unittest
import ci_wheel_audit as audit

H='a'*64
B='b'*64

def pin(name='sample',version='1.0',marker='',hashes=(H,)):
    source=f'{name}=={version}'+(' ; '+marker if marker else '')
    source+=' '+ ' '.join('--hash=sha256:'+h for h in hashes)
    return next(iter(audit.pins(source).values()))

def release(*entries):
    return {'info':{'name':'sample','version':'1.0','requires_python':'>=3.10'},'urls':list(entries)}

def artifact(filename,digest=H,kind='bdist_wheel',yanked=False,requires='>=3.10'):
    return {'filename':filename,'digests':{'sha256':digest},'packagetype':kind,
            'yanked':yanked,'requires_python':requires}

class WheelAuditTests(unittest.TestCase):
    def test_candidate_metadata_excludes_archives_yanked_and_wrong_platform(self):
        source=release(artifact('sample-1.0-py3-none-any.whl'),
                       artifact('sample-1.0.tar.gz',kind='sdist',digest=B),
                       artifact('sample-1.0-py3-none-manylinux2014_x86_64.whl',digest=B),
                       artifact('sample-1.0-cp310-cp310-win_amd64.whl',digest=B,yanked=True))
        source['info']['requires_dist']=['other>=1']
        result=audit.candidate_metadata('sample','1.0',lambda *_:source)
        self.assertEqual(result['proposed_pin'],'sample==1.0 --hash=sha256:'+H)
        self.assertEqual(result['requires_dist'],['other>=1'])
        self.assertEqual(len(result['wheels']),4)

    def test_candidate_metadata_rejects_missing_supported_minor(self):
        with self.assertRaisesRegex(ValueError,'no pinned compatible'):
            audit.candidate_metadata('sample','1.0',lambda *_:release(
                artifact('sample-1.0-cp311-cp311-win_amd64.whl')))

    def test_candidate_report_label_and_error_are_separate(self):
        from unittest.mock import patch
        from io import StringIO
        from contextlib import redirect_stdout
        out=StringIO()
        with patch.object(audit,'candidate_metadata',side_effect=[{'name':'sample'},ValueError('missing wheel')]), redirect_stdout(out):
            audit.report_candidates('{"sample":"1.0","other":"2.0"}',label='PGMPY')
        self.assertIn('PGMPY_CANDIDATE {"name": "sample"}',out.getvalue())
        self.assertIn('PGMPY_CANDIDATE_ERROR',out.getvalue())

    def test_universal_wheel_all_minors(self):
        out=audit.audit(pin(),lambda *_:release(artifact('sample-1.0-py3-none-any.whl')))
        self.assertEqual(set(out),{'3.10','3.11','3.12','3.13'})

    def test_source_archive_hash_and_yanked_rejected(self):
        for item in (artifact('sample-1.0.tar.gz',kind='sdist'),
                     artifact('sample-1.0-py3-none-any.whl',yanked=True)):
            with self.assertRaisesRegex(ValueError,'not published'):
                audit.audit(pin(),lambda *_:release(item))

    def test_abi3_windows_and_conditional_pins(self):
        out=audit.audit(pin(),lambda *_:release(artifact('sample-1.0-cp310-abi3-win_amd64.whl')))
        self.assertEqual(len(out),4)
        out=audit.audit(pin(marker='python_version < "3.11"'),lambda *_:release(
            artifact('sample-1.0-cp310-cp310-win_amd64.whl')))
        self.assertEqual(set(out),{'3.10'})

    def test_wrong_platform_missing_minor_and_requires_python(self):
        for item in (artifact('sample-1.0-cp311-cp311-win_amd64.whl'),
                     artifact('sample-1.0-py3-none-manylinux2014_x86_64.whl'),
                     artifact('sample-1.0-py3-none-any.whl',requires='>=3.11')):
            with self.assertRaisesRegex(ValueError,'no pinned compatible'):
                audit.audit(pin(),lambda *_:release(item))

    def test_extra_archive_pin_rejected_even_when_wheel_valid(self):
        with self.assertRaisesRegex(ValueError,'not published'):
            audit.audit(pin(hashes=(H,B)),lambda *_:release(
                artifact('sample-1.0-py3-none-any.whl'),
                artifact('sample-1.0.tar.gz',digest=B,kind='sdist')))

    def test_changed_rows_only(self):
        old='sample==1.0 --hash=sha256:'+H
        new=old+'\nother==2.0 --hash=sha256:'+B
        self.assertEqual([r[0].name for r in audit.changed(old,new)],['other'])
        self.assertEqual(audit.changed(old,new.splitlines()[0]),[])
        self.assertEqual(audit.changed(old,old+' \n# comment'),[])
        self.assertEqual(len(audit.changed(old,old.replace(H,B))),1)

    def test_rejects_unpinned_and_malformed_hash(self):
        for source in ('sample>=1 --hash=sha256:'+H,'sample==1.0',
                       'sample==1.0 --hash=sha256:bad'):
            with self.assertRaises(ValueError):audit.pins(source)

if __name__=='__main__':unittest.main()
