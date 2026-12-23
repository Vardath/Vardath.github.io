"""Pinned, local CPU text-to-image production using the installed OpenVINO IR.

The generation engine is a tool, not another conversational AI. No model
download, external request, arbitrary pipeline, or new dependency is selected
here. Exact publisher weights are verified by the existing installer.
"""
from __future__ import annotations
import argparse
import hashlib
import os
from pathlib import Path
import struct
import sys
import zlib

# The installed dedicated runtime invokes this exact script with -I.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local.media_tools import validate_image_prompt
from deepthort_local.multimedia_profile import model_path,installed
from deepthort_local.triad_profiles import ROOT,RUNTIME_VERSION


def encode_rgb(pixels,width,height):
    """Encode one bounded RGB8 raster; no optional image dependency."""
    if (width,height) not in ((256,256),(384,384),(512,512)):
        raise ValueError('Unsupported native raster dimensions')
    if not isinstance(pixels,bytes) or len(pixels)!=width*height*3:
        raise ValueError('Native raster must contain exact RGB8 pixels')
    # Reject a spatially uniform RGB field, including constant non-grey RGB.
    if pixels==pixels[:3]*(width*height):
        raise ValueError('Native diffusion produced a uniform image')
    stride=width*3
    raw=b''.join(b'\0'+pixels[i:i+stride] for i in range(0,len(pixels),stride))
    def chunk(kind,data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))
            +chunk(b'IDAT',zlib.compress(raw,6))+chunk(b'IEND',b''))


def render(prompt,width,height,steps,*,root=ROOT):
    validate_image_prompt(prompt,width,height,steps)
    if not installed(root):raise ValueError('Approve installation of the pinned local OpenVINO image model first')
    from importlib.metadata import version
    if version('openvino-genai')!=RUNTIME_VERSION:raise RuntimeError('Incorrect local OpenVINO GenAI runtime')
    from deepthort_local.native_offline import disable_openvino_telemetry
    disable_openvino_telemetry()
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',DIFFUSERS_OFFLINE='1',
                      OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    import openvino_genai as genai
    base=model_path(root)
    before=hashlib.sha256((base/'verified-install.json').read_bytes()).hexdigest()
    # One CPU worker inside the existing shared Windows Job Object. No GPU
    # discovery, external model identifier, or downloaded code.
    pipe=genai.Text2ImagePipeline(str(base),'CPU',INFERENCE_NUM_THREADS=1,NUM_STREAMS=1)
    def progress(step,total,latent):
        print(f'Native image step {step+1}/{total}',flush=True);return False
    tensor=pipe.generate(prompt,width=width,height=height,num_inference_steps=steps,
                         num_images_per_prompt=1,callback=progress)
    array=tensor.data
    if tuple(array.shape)!=(1,height,width,3) or str(array.dtype)!='uint8':
        raise ValueError('Expected one RGB8 raster from actual native diffusion')
    png=encode_rgb(array[0].tobytes(),width,height)
    if hashlib.sha256((base/'verified-install.json').read_bytes()).hexdigest()!=before:
        raise ValueError('Image checkpoint receipt changed during native generation')
    return png


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument('--model',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    p.add_argument('--prompt',required=True);p.add_argument('--width',required=True,type=int)
    p.add_argument('--height',required=True,type=int);p.add_argument('--steps',required=True,type=int)
    a=p.parse_args(argv)
    # Fixed installed checkpoint only; the caller cannot select another model.
    if a.model.absolute()!=model_path(ROOT).absolute():raise ValueError('Unreviewed local diffusion model')
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    if a.output.suffix.casefold()!='.png' or a.output.exists() or a.output.is_symlink():
        raise ValueError('Choose a new PNG output, never overwrite an existing image')
    from deepthort_local.source_security import linked
    def check_target():
        if (a.output.exists() or a.output.is_symlink() or
                any((p.exists() or p.is_symlink()) and linked(p) for p in a.output.absolute().parents)):
            raise ValueError('Existing or linked output path rejected')
    check_target()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    check_target()
    png=render(a.prompt,a.width,a.height,a.steps)
    from deepthort_local.artifact_media_checks import png as inspect
    inspect(png)
    from deepthort_local.typed_project_tool import publish
    publish(png,a.output,check_target,max_output=4*1024**2)
    print('IMAGE_SAVED: '+str(a.output),flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
