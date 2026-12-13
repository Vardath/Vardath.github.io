"""Turn a local model's bounded composition into checked raster pixels."""
import json
import re

from .formula_build import unique_mapping

WIDTH,HEIGHT=256,144
COLOR=re.compile(r'#[0-9a-f]{6}\Z',re.I)
SCHEMA={'sky','ground','horizon_y','sun','sun_center','sun_radius'}
# The model may choose layout and color only where the owner did not specify
# them. A complete explicit palette also supports drawing without weights.
EXPLICIT_COLOR=re.compile(r'(?i)\b(sky|ground|sun)\s*(?:colou?r\s*[:=]?|[:=])?\s*(#[0-9a-f]{6})(?![a-z0-9])')
EXPLICIT_POSITION=re.compile(r'(?i)\bsun\s+(?:(?:on|at|in)\s+(?:the\s+)?)?(left|right|cent(?:er|re))\b')
MANUAL=re.compile(
    r'(?i)\s*sky +(?P<sky>#[a-f0-9]{6}), +ground +(?P<ground>#[a-f0-9]{6}), +sun +(?P<sun>#[a-f0-9]{6})'
    r'(?:; +sun on the (?P<position>left|right|cent(?:er|re)))?\.?\s*')


def constraints(description):
    colors={}
    for role,color in EXPLICIT_COLOR.findall(description):
        role,color=role.casefold(),color.casefold()
        if role in colors and colors[role]!=color:
            raise ValueError(f'The description gives conflicting {role} colors')
        colors[role]=color
    positions={place.casefold().replace('centre','center') for place in EXPLICIT_POSITION.findall(description)}
    if len(positions)>1:
        raise ValueError('The description gives conflicting sun positions')
    return colors,next(iter(positions),None)


def owner_scene(description):
    """Only a complete, explicit local scene may render with no model."""
    match=MANUAL.fullmatch(description)
    if match is None:
        return None
    colors,where=constraints(description)
    x={'left':64,'right':192,'center':128}.get(where,128)
    return check_scene(json.dumps(dict(colors,horizon_y=104,sun_center=[x,49],sun_radius=24)))


def verify_constraints(scene,required):
    colors,where=required
    for role,color in colors.items():
        if scene[role].casefold()!=color:
            raise ValueError(f'The {role} must use the owner’s exact color {color}')
    x=scene['sun_center'][0]
    if where and not {'left':x<WIDTH//3,'center':WIDTH//3<=x<2*WIDTH//3,
                      'right':x>=2*WIDTH//3}[where]:
        raise ValueError(f'The sun must be in the {where} third of the canvas')



def check_scene(response):
    if len(response)>2048:
        raise ValueError('The model returned too much text for an illustration')
    raw=response.strip()
    fenced=re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',raw,re.I|re.S)
    scene=json.loads(fenced[1] if fenced else raw,object_pairs_hook=unique_mapping)
    if type(scene) is not dict or set(scene)!=SCHEMA:
        raise ValueError('Use exactly the six illustration fields')
    colors=[scene[k] for k in ('sky','ground','sun')]
    if not all(type(c) is str and COLOR.fullmatch(c) for c in colors) or len({c.lower() for c in colors})!=3:
        raise ValueError('Sky, ground and sun need distinct six-digit hex colours')
    h,center,r=scene['horizon_y'],scene['sun_center'],scene['sun_radius']
    if not (type(h) is int and 72<=h<=130 and type(r) is int and 6<=r<=35):
        raise ValueError('The horizon must be within 72–130 and the radius within 6–35')
    if not (type(center) is list and len(center)==2 and all(type(i) is int for i in center)):
        raise ValueError('Set sun_center to two integers [x,y]')
    x,y=center
    if not(r<x<WIDTH-1-r and r<y<h-r):
        raise ValueError('The entire sun must fit above the horizon and inside the canvas')
    return scene


def render_scene(scene,destination):
    from PIL import Image, ImageDraw
    with Image.new('RGB',(WIDTH,HEIGHT),scene['sky']) as canvas:
        draw=ImageDraw.Draw(canvas)
        h=scene['horizon_y']; x,y=scene['sun_center']; r=scene['sun_radius']
        draw.rectangle((0,h,WIDTH-1,HEIGHT-1),fill=scene['ground'])
        draw.ellipse((x-r,y-r,x+r,y+r),fill=scene['sun'])
        canvas.save(destination,'PNG')
    with Image.open(destination,formats=['PNG']) as reopened:
        reopened.load()
        observed=[reopened.getpixel(xy) for xy in [(0,0),(WIDTH-1,HEIGHT-1),(x,y)]]
        expected=[tuple(bytes.fromhex(scene[k][1:])) for k in ('sky','ground','sun')]
        if reopened.size!=(WIDTH,HEIGHT) or observed!=expected:
            raise ValueError('The reopened landscape did not match the checked composition')


def illustrate(checkpoint,owner_text,destination,*,on_revision=lambda _:None,active=lambda:True):
    required=constraints(owner_text)
    import openvino_genai as genai
    engine=genai.VLMPipeline(str(checkpoint),'CPU',INFERENCE_NUM_THREADS=2,NUM_STREAMS=1)
    config=genai.GenerationConfig()
    config.max_new_tokens,config.do_sample=160,False
    instruction=('Design a simple flat illustration for the owner request below. Canvas 256 by 144 pixels. '
                 'Supported composition: sky, flat ground, one sun. Return only a JSON object with six keys: '
                 'sky, ground, horizon_y, sun, sun_center, sun_radius. Use hex strings for colors, an integer '
                 'horizon_y between 72 and 130, a sun_radius between 6 and 35, and two integers [x,y] for sun_center. '
                 'Make the entire sun fit above the horizon and within the canvas. No Markdown or extra fields. '
                 'Follow the owner’s requested colours and placement, choosing unspecified details yourself. '
                 'Owner description: '+json.dumps(owner_text,ensure_ascii=False))
    complaint=''
    for attempt in range(3):
        if not active():
            raise ValueError('The work was stopped before the illustration was rendered')
        prompt=instruction if not complaint else instruction+' The previous candidate failed this exact check: '+complaint+'. Correct the coordinates or format.'
        response=engine.generate(prompt,images=[],videos=[],generation_config=config).texts[0].split('</think>')[-1]
        try:
            scene=check_scene(response)
            verify_constraints(scene,required)
        except ValueError as error:
            complaint=str(error)[:180]
            if attempt<2:
                on_revision(complaint)
            continue
        render_scene(scene,destination)
        return
    raise ValueError('The local model did not produce a valid landscape: '+complaint)
