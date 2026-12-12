"""Local scoped image analysis, loaded only when requested, no network tool."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path

FORMATS={'.jpg':{'JPEG'},'.jpeg':{'JPEG'},'.png':{'PNG'},'.webp':{'WEBP'},'.ppm':{'PPM'}}
MAX_BYTES=20*1024*1024
MAX_PIXELS=10_000_000


def image_source(workspace, relative):
    root=Path(workspace).resolve(strict=True)
    relative=Path(relative)
    if relative.is_absolute() or '..' in relative.parts or relative.suffix.lower() not in FORMATS:
        raise ValueError('Use a supported image file inside the selected project')
    file=(root/relative).resolve(strict=True)
    if not file.is_relative_to(root) or not file.is_file():
        raise ValueError('Image must be an ordinary file inside the selected project')
    with file.open('rb') as handle:
        data=handle.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError('Image exceeds the current local inspection size')
    return file.relative_to(root).as_posix(),data,FORMATS[relative.suffix.lower()]


def analyze_image(workspace, relative, question, model, *, expected_sha256=None):
    name,data,formats=image_source(workspace,relative)
    identity=sha256(data).hexdigest()
    if expected_sha256 is not None and identity!=expected_sha256:
        raise ValueError('The queued image changed before local inference; no image was reviewed')
    from PIL import Image
    import numpy as np
    import openvino as ov
    import openvino_genai as genai

    with Image.open(BytesIO(data),formats=list(formats)) as image:
        size=tuple(image.size)
        if size[0]*size[1]>MAX_PIXELS:
            raise ValueError('Too many pixels for an on-demand local visual query')
        image.thumbnail((1600,1600))
        pixels=np.ascontiguousarray(np.array(image.convert('RGB'),dtype=np.uint8)[None])
    p=genai.VLMPipeline(str(model),'CPU',INFERENCE_NUM_THREADS=2,NUM_STREAMS=1)
    config=genai.GenerationConfig()
    config.max_new_tokens,config.do_sample=160,False
    response=p.generate(question,images=[ov.Tensor(pixels)],videos=[],generation_config=config)
    text=response.texts[0].split('</think>')[-1].strip()
    if not text:
        raise ValueError('The image model provided no usable result')
    return dict(image=name,image_sha256=identity,original_dimensions=size,
                analyzed_dimensions=(pixels.shape[2],pixels.shape[1]),response=text,
                evidence='local vision model observation; not independent verification')
