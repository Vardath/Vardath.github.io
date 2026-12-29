"""Local, synthetic narration from project text with resumable verified speech segments."""
from array import array
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from .media_process import run_media
from tempfile import TemporaryDirectory
import wave

from .video import digest,local_file,media_tool

VOICES={'awb','kal','kal16','rms','slt'}
SAMPLE_RATE=16000

# The scripts are fixed; the project text is read as data, not PowerShell source.
SAPI_START=r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$synth=[System.Speech.Synthesis.SpeechSynthesizer]::new()
"""
SAPI_NAME=SAPI_START+r"""
try { [Console]::WriteLine($synth.Voice.Name) }
finally { $synth.Dispose() }
"""
SAPI_RENDER=SAPI_START+r"""
try {
    $format=[System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(
        16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
        [System.Speech.AudioFormat.AudioChannel]::Mono)
    $here=(Get-Location).ProviderPath
    $synth.SetOutputToWaveFile([IO.Path]::Combine($here,'segment.wav'),$format)
    $synth.Speak([IO.File]::ReadAllText([IO.Path]::Combine($here,'script.txt')))
    $synth.SetOutputToNull()
} finally { $synth.Dispose() }
"""


def windows_speech(script,scope,keep_running=None):
    root=os.environ.get('SystemRoot')
    if not root or not Path(root).is_absolute():
        raise ValueError('Windows speech needs the system PowerShell installation')
    exe=Path(root)/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if not exe.is_file():
        raise ValueError('Windows system PowerShell is not installed')
    result=run_media([exe,'-NoProfile','-NonInteractive','-Command',script],cwd=scope,
                     keep_running=keep_running,timeout=90)
    if result.returncode:
        raise RuntimeError('Windows speech did not complete: '+result.stderr.strip()[:260])
    return result.stdout.strip()


def samples(path):
    with wave.open(str(path),'rb') as f:
        if f.getnchannels()!=1 or f.getsampwidth()!=2 or f.getframerate()!=SAMPLE_RATE:
            raise ValueError('Unexpected narration WAV profile')
        frames=f.getnframes()
        seen=0
        voiced=False
        while block:=f.readframes(32768):
            seen+=len(block)//2
            voiced|=any(block)
    if not voiced or seen!=frames:
        raise ValueError('Speech synthesis did not produce a complete non-silent segment')
    return frames


def active_audio_seconds(path,*,keep_running=None):
    """Estimate audible synthetic speech, excluding quiet 20 ms PCM windows.

    This measures signal energy, not words. It is independent of the WAV header
    duration and runs in bounded memory even for a long narration.
    """
    window=SAMPLE_RATE//50
    threshold_squared=180**2  # roughly -45 dBFS RMS for 16-bit PCM
    audible=seen=chunks=0
    with wave.open(str(path),'rb') as source:
        if (source.getnchannels(),source.getsampwidth(),source.getframerate())!=(1,2,SAMPLE_RATE):
            raise ValueError('Unexpected narration WAV profile')
        while block:=source.readframes(window*128):
            if chunks%32==0 and keep_running is not None and not keep_running():
                raise RuntimeError('This media job no longer owns the worker lease')
            chunks+=1
            values=array('h')
            values.frombytes(block)
            if sys.byteorder!='little':
                values.byteswap()
            seen+=len(values)
            for start in range(0,len(values),window):
                packet=values[start:start+window]
                if sum(value*value for value in packet)>=len(packet)*threshold_squared:
                    audible+=len(packet)
        if seen!=source.getnframes():
            raise ValueError('The narration is missing PCM samples')
    return audible/SAMPLE_RATE


def make_sections(file):
    with file.open('rb') as f:
        raw=f.read(16*1024*1024+1)
    if len(raw)>16*1024*1024:
        raise ValueError('Split very large narrative scripts into independent production stages')
    return sections_from_bytes(raw)


def sections_from_bytes(raw):
    text=raw.decode('utf-8','strict')
    sections=[]
    for paragraph in re.split(r'\n\s*\n',text.strip()):
        # Local third-party speech wants short utterances; split without truncating a script.
        words=paragraph.split()
        for start in range(0,len(words),85):
            sections.append(' '.join(words[start:start+85]))
    if not sections:
        raise ValueError('The narration script is empty')
    return sections,sha256(raw).hexdigest()


def narrate(workspace,script,output,voice=None,ffmpeg=None,*,progress=None,recover_existing=False,publish=None,keep_running=None,inline=None):
    root=Path(workspace).resolve(strict=True)
    sapi=sys.platform=='win32' and voice is None
    if not sapi:
        voice='slt' if voice is None else voice
        if voice not in VOICES:
            raise ValueError('Unknown local synthetic voice')
        tool=media_tool(ffmpeg,'ffmpeg')
    if Path(output).name!=output or not output.lower().endswith('.wav'):
        raise ValueError('Choose a new project WAV filename')
    dest=root/output
    if dest.is_symlink() or (dest.exists() and (not recover_existing or not dest.is_file())):
        raise FileExistsError('Narration will not overwrite an existing file')
    if inline is not None:
        if script is not None or type(inline) is not str or not 1<=len(inline)<=900 or not inline.isprintable():
            raise ValueError('Use one bounded inline narration or one local script')
        sections,script_hash=sections_from_bytes(inline.encode('utf-8'))
    else:
        source=local_file(root,script,{'.txt','.md'})
        sections,script_hash=make_sections(source)
    if sapi:
        voice=windows_speech(SAPI_NAME,root,keep_running)
        if not voice:
            raise RuntimeError('No Windows system voice is installed')
    backend='sapi' if sapi else 'flite'
    cache=root/'.cobble-speech-segments'
    if cache.is_symlink() or (cache.exists() and not cache.is_dir()):
        raise ValueError('Speech segment cache must be an ordinary project directory')
    cache.mkdir(exist_ok=True)
    verified=[]
    reused=0
    emit_every=max(1,len(sections)//20)
    for segment_number,text in enumerate(sections,1):
        if keep_running is not None and not keep_running():
            raise RuntimeError('This media job no longer owns the worker lease')
        key=sha256(f'{backend}:v1:{voice}:{SAMPLE_RATE}:{text}'.encode()).hexdigest()
        segment=cache/(key+'.wav')
        receipt=cache/(key+'.json')
        if segment.is_symlink() or receipt.is_symlink():
            raise ValueError('Speech checkpoint cannot be a link')
        if segment.exists() and receipt.exists():
            report=json.loads(receipt.read_bytes())
            if digest(segment)!=report['sha256'] or samples(segment)!=report['frames']:
                raise ValueError('Stored speech segment failed verification')
            frames=report['frames']
            reused+=1
        else:
            with TemporaryDirectory(prefix='speech-',dir=cache) as temp:
                scope=Path(temp)
                (scope/'script.txt').write_text(text,encoding='utf-8')
                staging=scope/'segment.wav'
                if sapi:
                    windows_speech(SAPI_RENDER,scope,keep_running)
                else:
                    result=run_media([tool,'-hide_banner','-loglevel','error','-nostdin','-n','-f','lavfi',
                                '-i',f'flite=textfile=script.txt:voice={voice}',
                                '-ar',str(SAMPLE_RATE),'-ac','1','-c:a','pcm_s16le',staging],
                               cwd=scope,keep_running=keep_running)
                    if result.returncode:
                        raise RuntimeError('Local speech synthesis failed: '+result.stderr[:260])
                frames=samples(staging)
                proof={'sha256':digest(staging),'frames':frames}
                try:
                    os.link(staging,segment)
                except FileExistsError:
                    if segment.is_symlink() or digest(segment)!=proof['sha256']:
                        raise ValueError('Existing speech checkpoint differs from verified bytes')
                local=scope/'receipt.json'
                local.write_text(json.dumps(proof))
                try:
                    os.link(local,receipt)
                except FileExistsError:
                    if receipt.is_symlink() or json.loads(receipt.read_bytes())!=proof:
                        raise ValueError('Existing speech receipt differs from verified bytes')
        verified.append((segment,frames))
        if progress and (segment_number==1 or segment_number%emit_every==0 or segment_number==len(sections)):
            progress(f'Checked {segment_number}/{len(sections)} narration segments ({reused} reused).')
    if progress:
        progress('All narration segments verified; assembling the local WAV.')
    with TemporaryDirectory(prefix='assembly-',dir=cache) as temp:
        staging=Path(temp)/'narration.wav'
        with wave.open(str(staging),'wb') as final:
            final.setnchannels(1)
            final.setsampwidth(2)
            final.setframerate(SAMPLE_RATE)
            for segment,_ in verified:
                if keep_running is not None and not keep_running():
                    raise RuntimeError('This media job no longer owns the worker lease')
                with wave.open(str(segment),'rb') as part:
                    while block:=part.readframes(32768):
                        final.writeframesraw(block)
        wanted=sum(frames for _,frames in verified)
        if samples(staging)!=wanted:
            raise OSError('Narration length does not match verified segments')
        identity=digest(staging)
        def commit():
            try:
                os.link(staging,dest)
            except FileExistsError:
                if not recover_existing or dest.is_symlink() or not dest.is_file() or digest(dest)!=identity:
                    raise FileExistsError('The existing narration differs from the verified job; it was not overwritten') from None
            if dest.is_symlink() or digest(dest)!=identity:
                raise OSError('Reopened narration changed after verification')
        if publish is None:
            commit()
        elif not publish(commit):
            raise RuntimeError('The job no longer owns narration publication')
    return {'artifact':dest.name,'sha256':identity,'script_sha256':script_hash,'segments':len(verified),
            'reused_segments':reused,'actual_seconds':wanted/SAMPLE_RATE,'synthetic_voice':voice,'speech_backend':backend}
