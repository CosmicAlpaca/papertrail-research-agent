"""Build a SILENT feature tour from real browser captures and benefit captions.

Capture manifest: work/silent-tour/tour.json. Search waits are omitted.
There is deliberately no speech generation, microphone capture or audio track.
"""
import json
import shutil
import subprocess
from pathlib import Path
import imageio_ffmpeg

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'work/silent-tour'
scenes=json.loads((WORK/'tour.json').read_text(encoding='utf8'))
shutil.copy2('C:/Windows/Fonts/arial.ttf',WORK/'font.ttf')
shutil.copy2('C:/Windows/Fonts/arialbd.ttf',WORK/'bold.ttf')
ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
total=0
for number,scene in enumerate(scenes,1):
    (WORK/f'title-{number}.txt').write_text(scene['title'],encoding='utf8')
    (WORK/f'benefit-{number}.txt').write_text(scene['benefit'],encoding='utf8')
    lines=[]
    for filename in scene['files']:
        lines.extend([f"file '{Path(filename).name}'",'duration 0.15'])
    lines.extend([f"file '{Path(scene['files'][-1]).name}'",f"duration {scene.get('hold',7)}",f"file '{Path(scene['files'][-1]).name}'"])
    (WORK/f'timeline-{number}.txt').write_text('\n'.join(lines),encoding='utf8')
    seconds=.15*len(scene['files'])+scene.get('hold',7)
    total+=seconds
    filters=('fps=12,scale=1280:800:force_original_aspect_ratio=decrease,'
        'pad=1280:920:(ow-iw)/2:0:color=0x081329,'
        f'drawtext=fontfile=bold.ttf:textfile=title-{number}.txt:fontcolor=0xf5f9ff:fontsize=24:x=35:y=824,'
        f'drawtext=fontfile=font.ttf:textfile=benefit-{number}.txt:fontcolor=0xb7cbed:fontsize=18:x=35:y=867')
    subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',f'timeline-{number}.txt',
        '-vf',filters,'-t',str(seconds),'-an','-c:v','libx264','-preset','fast','-crf','21','-pix_fmt','yuv420p',f'part-{number}.mp4'],cwd=WORK,check=True)
    print('Encoded silent scene',number,scene['title'],flush=True)
(WORK/'concat.txt').write_text('\n'.join(f"file 'part-{i}.mp4'" for i in range(1,len(scenes)+1)),encoding='utf8')
output=ROOT/'outputs/PaperTrail-Feature-Tour.mp4'
subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i','concat.txt','-an','-c','copy','-movflags','+faststart',str(output)],cwd=WORK,check=True)
if total>300:raise RuntimeError('Trim the tour to less than five minutes.')
print('Silent tour:',round(total,1),'seconds;',round(output.stat().st_size/1e6,2),'MB')
