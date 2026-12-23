"""Real local codec and full-song MIDI contracts; installed Windows is separate."""
import array,json,math,shutil,subprocess,wave
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from deepthort_local import media_exports as m,long_music as lm
from deepthort_local.video_tools import find_pair

def native(command,folder,cancelled=None,seconds=300):
    if cancelled and cancelled():raise ValueError('cancelled')
    r=subprocess.run(command,cwd=folder,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False,timeout=seconds)
    if r.returncode:raise ValueError('Codec failed: '+r.stdout.decode('utf8',errors='replace')[-300:])
    return r.stdout.decode('utf8',errors='replace')

def source_wave(path,seconds=2):
    with wave.open(str(path),'wb') as f:
        f.setnchannels(2);f.setsampwidth(2);f.setframerate(lm.RATE)
        data=array.array('h',(int(7000*math.sin(2*math.pi*440*i/lm.RATE)) for i in range(seconds*lm.RATE) for _ in range(2)))
        f.writeframes(data.tobytes())

class Formats(unittest.TestCase):
    def test_requested_formats(self):
        self.assertEqual(m.requested_formats('Compose 3 minute song as MP3 and FLAC','audio'),['mp3','flac'])
        self.assertEqual(m.requested_formats('Create a WAV song','audio'),['wav'])
        self.assertEqual(m.requested_formats('Make a 3-minute song, MP3 please.','audio'),['mp3'])
        self.assertEqual(m.requested_formats('Write a song. FLAC/WAV/MIDI please','audio'),['flac','wav','midi'])
        self.assertEqual(m.requested_formats('Create a short video. WEBM please','video'),['webm'])
        self.assertEqual(m.requested_formats('Create a video from my MP3 source, in MKV','video'),['mkv'])
        self.assertEqual(m.requested_formats('Create a video using an MP3 as input','video'),['mp4'])
        self.assertEqual(m.requested_formats('Make a song about the mid ocean','audio'),['wav'])
        self.assertEqual(m.requested_formats('Write a song in MIDI format','audio'),['midi'])
        self.assertEqual(m.requested_formats('Produce a 30-second video in WEBM','video'),['webm'])
        self.assertEqual(m.requested_formats('Create a video using an MP3 source','video'),['mp4'])
        with self.assertRaises(ValueError):m.requested_formats('Export video as .unknown','video')
        with self.assertRaises(ValueError):m.requested_formats('Create a video in GIF format','video')
        with self.assertRaises(ValueError):m.requested_formats('Export a song to APE format','audio')
        self.assertEqual(m.requested_formats('Write a song for a fantasy game','audio'),['wav'])

    def test_ffprobe_metadata_is_separate_and_decoder_errors_fail_closed(self):
        with TemporaryDirectory() as d:
            root=Path(d);source=root/'clip.webm'
            calls=[]
            def runner(args,folder,cancelled,seconds):
                self.assertIn('-count_frames',args)
                report=Path(args[args.index('-o')+1])
                report.write_text('{"streams":[],"format":{}}',encoding='utf8')
                calls.append(report)
                return ''
            self.assertEqual(m._probe('ffprobe',source,root,runner,None,frames=True),{'streams':[],'format':{}})
            self.assertFalse(calls[0].exists())
            def bad(args,folder,cancelled,seconds):
                runner(args,folder,cancelled,seconds)
                return '[vp9] invalid frame'
            with self.assertRaisesRegex(ValueError,r'FFprobe reported an error for \.webm: .*invalid frame'):
                m._probe('ffprobe',source,root,bad,None,frames=True)

    @unittest.skipUnless(find_pair(),'Local actual FFmpeg pair not present; not a pass')
    def test_real_audio_exports_and_tamper_rejection(self):
        with TemporaryDirectory() as d:
            source=Path(d)/'mix.wav';source_wave(source);before=source.read_bytes()
            for fmt in ('flac','mp3','ogg','opus','m4a','aac','aiff','wma','au','caf','mka'):
                path,receipt=m.export(source,fmt,'audio',runner=native)
                self.assertTrue(path.is_file());self.assertEqual(path.suffix,'.'+fmt)
                result=receipt['verification'];self.assertTrue(result['full_decode_verified'])
                self.assertAlmostEqual(result['decoded_seconds'],2,delta=.12)
                self.assertEqual(result['channels'],2)
                if fmt in ('flac','aiff','au','caf','mka'):self.assertTrue(result['lossless_pcm_verified'])
                self.assertEqual(m.export(source,fmt,'audio',runner=lambda *a,**k:self.fail('Accepted export regenerated'))[0],path)
            self.assertEqual(source.read_bytes(),before)
            (source.parent/'exports/mix.flac').write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError,'changed'):m.export(source,'flac','audio',runner=native)

    @unittest.skipUnless(find_pair(),'Local actual FFmpeg pair not present; not a pass')
    def test_real_video_export_preserves_frames_resolution_and_audio(self):
        ff,probe=find_pair()
        with TemporaryDirectory() as d:
            root=Path(d);source=root/'video.mp4';wav=root/'audio.wav';source_wave(wav)
            native([ff,'-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc2=size=96x64:rate=24:duration=2',
                    '-i',str(wav),'-map','0:v:0','-map','1:a:0','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-threads','1',str(source)],root)
            for fmt in ('mkv','webm','mov','avi','m4v','wmv','ts','flv','ogv'):
                out,receipt=m.export(source,fmt,'video',runner=native)
                r=receipt['verification'];self.assertTrue(r['full_decode_verified'])
                self.assertEqual((r['width'],r['height'],r['frames']),(96,64,48))
                self.assertAlmostEqual(r['source_seconds'],r['decoded_seconds'],delta=.25)
            # Independently exercise the precise retry branch even when the
            # installed FFmpeg build has fixed the original encoder defect.
            # Both attempted outputs are actual encodes; only the first
            # validator diagnostic is injected here, never the success.
            retry=root/'retry.mp4';shutil.copyfile(source,retry);before=retry.read_bytes()
            attempted=[]
            def with_one_diagnostic(args,folder,cancelled,seconds):
                result=native(args,folder,cancelled,seconds)
                if args[0]==probe and str(args[-1]).endswith('.ogv') and not attempted:
                    attempted.append('initial-invalid')
                    return '[theora] error in unpack_block_qpis'
                if args[0]==ff and '-g' in args and args[args.index('-g')+1]=='1':
                    attempted.append('intra-only')
                return result
            out,receipt=m.export(retry,'ogv','video',runner=with_one_diagnostic)
            self.assertEqual(attempted,['initial-invalid','intra-only'])
            r=receipt['verification'];self.assertTrue(r['full_decode_verified'])
            self.assertEqual(r['encoder_recovery'],'theora_intra_only_after_invalid_block_qpi')
            self.assertEqual((r['width'],r['height'],r['frames']),(96,64,48))
            self.assertEqual(retry.read_bytes(),before)
            # A different decoder error must never be reclassified or accepted.
            bad=root/'bad.mp4';shutil.copyfile(source,bad)
            def invalid(args,folder,cancelled,seconds):
                result=native(args,folder,cancelled,seconds)
                if args[0]==probe and str(args[-1]).endswith('.ogv'):return '[theora] invalid header'
                return result
            with self.assertRaisesRegex(ValueError,'invalid header'):m.export(bad,'ogv','video',runner=invalid)
            self.assertFalse((root/'exports'/'bad.ogv').exists())

    def test_full_symbolic_midi_is_not_a_short_phrase_or_renamed_wav(self):
        with TemporaryDirectory() as d:
            root=Path(d);(root/'complete').mkdir()
            rows=lm.grid(180,120)
            receipts=[]
            for row in rows:
                p=root/f"phrase-{row['index']:04d}";p.mkdir()
                value={'bpm':120,'parts':[{'name':'Lead','program':0,'notes':[[0,row['ticks'],60+row['index'],80]]}]}
                data=lm.arrangement.midi(value);(p/'section.mid').write_bytes(data)
                receipts.append({'grid':row,'midi_sha256':lm.hash_file(p/'section.mid')})
            path,result=m.join_song_midi(root,rows,receipts,180,120)
            self.assertEqual(result['duration_seconds'],180);self.assertEqual(result['notes'],len(rows))
            self.assertTrue(result['full_symbolic_roundtrip_verified']);self.assertEqual(path.suffix,'.mid')
            self.assertEqual(m.join_song_midi(root,rows,receipts,180,120)[0],path)
            with path.open('ab') as f:f.write(b'changed')
            with self.assertRaisesRegex(ValueError,'changed'):m.join_song_midi(root,rows,receipts,180,120)

if __name__=='__main__':unittest.main()
