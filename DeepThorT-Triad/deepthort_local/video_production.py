"""Execute the existing reviewed video stages from one saved user request."""
from pathlib import Path
from .chat_action_router import is_video_production_request,allows_video_stock
from . import video_planning,local_speech,video_visuals,video_render


def produce(state,request,client,council,*,review,select,cancelled,stage):
    if not is_video_production_request(request['prompt']):
        raise ValueError('Expected a request for a finished video')
    state=Path(state)
    def stop():
        if cancelled():raise ValueError('Video production cancelled or deferred; checked stage outputs retained')
    def note(message):
        stop()
        stage(message)
    stop()
    video_render.tools()  # check the renderer before spending time producing assets
    path=state/'video-plans'/f"request-{request['id']}.json"
    note('Video: planning script and storyboard')
    if path.exists():
        plan=video_planning.load_plan(path,request)
    else:
        plan=video_planning.create_plan(client,council,request,review=review,cancelled=cancelled,stage=stage)
        stop()
        video_planning.save_plan(path.parent,request,plan)
    stock=allows_video_stock(request['prompt'])
    for row in plan['scripts']:
        if row['asset_source']=='provided':
            raise ValueError(f"Video scene {row['scene']} requires a supplied image; no asset was invented")
        if row['asset_source']=='stock' and not stock:
            raise ValueError(f"Video scene {row['scene']} requires stock images; explicitly request stock images or revise for local generation")
    note('Video: producing local narration')
    _,audio_path=local_speech.narrate(state/'video-audio',request,plan,cancelled=cancelled,stage=stage)
    note('Video: acquiring scene images')
    visual_root=state/'video-visuals'
    manifest,_=video_visuals.status(visual_root,request,plan)
    for row in plan['scripts']:
        n=row['scene']
        if n not in manifest['missing']:continue
        mode=row['asset_source']
        if mode=='either':mode='stock' if stock else 'generate'
        note(f'Video: acquire {mode} visual for scene {n}')
        video_visuals.assign(visual_root,request,plan,n,mode,
            review=lambda proposal,focus:review(proposal,focus).get('accepted') is True,
            select=select,cancelled=cancelled)
    note('Video: rendering and checking playable MP4')
    result,folder=video_render.render(state/'video-renders',request,plan,audio_path.parent,visual_root,
        cancelled=cancelled,stage=stage)
    stop()
    v=result['verification']
    research=sum(len(row['research_needed']) for row in plan['scripts'])
    return (f"Rendered local MP4: {v['width']}x{v['height']}, {v['fps']} fps, {v['duration_seconds']:.2f}s.\n"
            f"Requested storyboard target: {plan['outline']['target_seconds']}s; actual duration follows synthesized narration.\n"
            f"Video: {folder/'video.mp4'}\nScript/storyboard: {path}\n"
            f"Subtitles: {folder/'captions.srt'}\nCredits: {folder/'credits.json'}\n"
            f"Verified full decode, stream format, measured audio and non-silence. "
            f"Unresolved research items: {research}. Visual quality, speech intelligibility, factual accuracy, "
            "publication rights and approximate caption timing still require review. Nothing uploaded.")
