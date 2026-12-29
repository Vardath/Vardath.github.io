"""Render and seek a synthetic ten-hour MP4 through Cobble's public entry point."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,ffmpeg,ffprobe,receipt=(Path(x).resolve(strict=False) for x in sys.argv[1:])

def run(*args,timeout=30):
    return subprocess.run(args,capture_output=True,check=True,timeout=timeout).stdout

with TemporaryDirectory(prefix='cobble-ten-hour-sample-') as raw:
    workspace=Path(raw).resolve()
    for name,pixel in [('first',bytes([225,30,25])),('later',bytes([20,45,215]))]:
        (workspace/(name+'.ppm')).write_bytes(b'P6\n48 32\n255\n'+pixel*48*32)
    (workspace/'scenes.json').write_text(json.dumps([
        {'image':'first.ppm','seconds':18000},{'image':'later.ppm','seconds':18000}]),encoding='utf-8')
    result=json.loads(run(sys.executable,'-I',archive,'--state',workspace/'state.sqlite',
        '--workspace',workspace,'--ffmpeg',ffmpeg,'--ffprobe',ffprobe,
        '--render-video-manifest','scenes.json','--video-name','ten-hour-fixture.mp4',timeout=360))
    artifact=workspace/'ten-hour-fixture.mp4'
    assert result['frames']==864000 and result['checkpoint_clips']==300,result
    assert result['distinct_scene_clips']==2 and result['cached_scenes']==298,result
    independent=json.loads(run(ffprobe,'-v','error','-select_streams','v:0','-show_entries',
        'format=duration:stream=nb_frames','-of','json',artifact))
    assert abs(float(independent['format']['duration'])-36000)<.05,independent
    assert int(independent['streams'][0]['nb_frames'])==864000,independent
    expected={1:0,17999:0,18001:2,35999:2}
    observed={}
    for second,channel in expected.items():
        pixel=run(ffmpeg,'-v','error','-ss',str(second),'-i',artifact,'-frames:v','1',
            '-vf','crop=32:32,scale=1:1,format=rgb24','-pix_fmt','rgb24','-f','rawvideo','-')
        assert len(pixel)==3,(second,pixel)
        assert pixel[channel]>110 and pixel[channel]-max(v for i,v in enumerate(pixel) if i!=channel)>60,(second,pixel)
        observed[str(second)]=list(pixel)
    with artifact.open('rb') as output:
        from hashlib import file_digest
        assert file_digest(output,'sha256').hexdigest()==result['sha256']
    evidence={'platform':sys.platform,'duration_seconds':36000,'frames_from_reopened_stream':864000,
              'decoded_seek_sample_rgb':observed,'fixture':'two synthetic repeated still images, no narration',
              'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),'video_sha256':result['sha256']}
    print(json.dumps(evidence))
    receipt.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
