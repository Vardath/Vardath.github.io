"""Bind an extension to an immutable, completed original request.

This is called only after a trusted conversation record has identified the
original request. Never treat an arbitrary file, folder name, or self-declared
provenance from a model as a verified original.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import stat

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def digest(value):return hashlib.sha256(value).hexdigest()

def safe(path, *, directory=False):
    path=Path(path)
    st=path.lstat()
    if stat.S_ISLNK(st.st_mode) or bool(getattr(st,"st_file_attributes",0)&0x400):
        raise ValueError("Linked original composition path rejected")
    if not (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)):
        raise ValueError("Unexpected original composition file type")
    return st

def identity(st):return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
def json_file(path):
    before=safe(path)
    if not 0<before.st_size<=2*1024*1024:raise ValueError("Original receipt has invalid size")
    raw=Path(path).read_bytes()
    if identity(safe(path))!=identity(before) or len(raw)!=before.st_size:raise ValueError("Original receipt changed during verification")
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:raise ValueError("Duplicate receipt key")
            result[k]=v
        return result
    def invalid(x):raise ValueError("Invalid JSON literal")
    value=json.loads(raw.decode("utf8"),object_pairs_hook=pairs,parse_constant=invalid)
    if not isinstance(value,dict):raise ValueError("Original receipt must be an object")
    return value,digest(raw)

def hash_file(path):
    before=safe(path)
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    if identity(safe(path))!=identity(before):raise ValueError("Original file changed during verification")
    return h.hexdigest()

def source_directory(state, source, prior_request):
    """Derive exact path from authenticated previous conversation request."""
    if (prior_request.get("id")!=source.request_id or prior_request.get("project")!=source.project
        or prior_request.get("chat_id")!=source.chat_id or not isinstance(prior_request.get("prompt"),str)):
        raise ValueError("Original request does not match verified conversation")
    scope={"id":source.request_id,"project":source.project,"chat_id":source.chat_id,
           "prompt_sha256":digest(prior_request["prompt"].encode("utf8")),"seconds":source.seconds}
    expected=digest(canonical(scope).encode("utf8"))
    if source.scope_sha256!=expected:raise ValueError("Original source scope digest differs")
    base=Path(state)
    safe(base,directory=True);base=base/"long-music";safe(base,directory=True)
    root=base/("request-"+str(source.request_id)+"-"+expected[:20]);safe(root,directory=True)
    actual,scope_sha=json_file(root/"scope.json")
    if actual!=scope:raise ValueError("Stored scope differs from original conversation request")
    if scope_sha!=expected:raise ValueError("Stored scope is not canonical or has changed")
    return root,scope

def verify_completed_receipt(root, scope, source, *, sample_rate):
    """Verify saved source identity and every retained artifact's bytes.

    Exact original audio duration and musical score semantics must ALSO be
    verified using the installed composer's existing inspect/audit functions.
    This function does not run music synthesis or claim musical correctness.
    """
    root=Path(root);safe(root,directory=True)
    complete=root/"complete";safe(complete,directory=True)
    report,checksum=json_file(complete/"receipt.json")
    frames=source.seconds*sample_rate
    if (checksum!=source.receipt_sha256 or report.get("schema")!="cobble-long-music-v1"
        or report.get("target_seconds")!=source.seconds or report.get("sample_rate")!=sample_rate
        or report.get("frames")!=frames or report.get("duration_seconds")!=source.seconds):
        raise ValueError("Original completed receipt does not match trusted record")
    count=report.get("segment_count")
    if type(count) is not int or count<1 or count>frames:raise ValueError("Invalid phrase count")
    audio=report.get("audio")
    if not isinstance(audio,dict) or "mix.wav" not in audio:raise ValueError("Missing original mix receipt")
    names=set(audio)
    if names!={"mix.wav"}|{f"stem-{i+1:02d}.wav" for i in range(len(names)-1)} or not 2<=len(names)<=6:
        raise ValueError("Unexpected original stem names")
    def verify_audio(folder, expected, nframes):
        if not isinstance(expected,dict) or set(expected)!=names:raise ValueError("Original audio inventory differs")
        result={}
        for n in sorted(names):
            row=expected[n]
            if not isinstance(row,dict) or row.get("frames")!=nframes or row.get("sha256")!=hash_file(folder/n):
                raise ValueError("Stored original audio differs")
            result[n]=row["sha256"]
        return result
    complete_hashes=verify_audio(complete,audio,frames)
    receipts=[];phrase_hashes=[];cursor=0
    for i in range(1,count+1):
        folder=root/f"phrase-{i:04d}";safe(folder,directory=True)
        r,r_sha=json_file(folder/"receipt.json")
        grid=r.get("grid",{});n=grid.get("frames")
        if (grid.get("index")!=i or grid.get("start_frame")!=cursor or type(n) is not int
            or n<=0 or n>20*sample_rate or cursor+n>frames):
            raise ValueError("Original phrase timeline differs")
        midi=hash_file(folder/"section.mid")
        if r.get("midi_sha256")!=midi:raise ValueError("Original phrase score differs")
        audio_hashes=verify_audio(folder,r.get("audio"),n)
        extra={}
        if "vocal_midi_sha256" in r:
            lyric,lyric_sha=json_file(folder/"vocal-score.json")
            voice=hash_file(folder/"vocal.mid")
            if r["vocal_midi_sha256"]!=voice or r.get("vocal_score_sha256")!=digest(canonical(lyric).encode("utf8")):
                raise ValueError("Original vocal score differs")
            extra={"vocal.mid":voice,"vocal-score.json":lyric_sha}
        phrase_hashes.append({"index":i,"receipt_sha256":r_sha,"section.mid":midi,"audio":audio_hashes,**extra})
        receipts.append(r);cursor+=n
    if cursor!=frames or report.get("phrase_receipts_sha256")!=digest(canonical(receipts).encode("utf8")):
        raise ValueError("Original phrase receipts do not bind the completed mix")
    return {"source_request_id":source.request_id,"scope_sha256":source.scope_sha256,
            "completed_receipt_sha256":checksum,"frames":frames,"audio":complete_hashes,
            "phrases":phrase_hashes,"provenance":source.provenance,"semantic_musical_audit_verified":False}
