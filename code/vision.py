"""Inspect media separately from placement instructions. Keep exact observation provenance."""
import hashlib
import shutil
import sys
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from archive import DATA
from providers import many, obj

TEXT = dict(type='string')
INT = dict(type='integer')
MEDIA = obj(observations=many(obj(time_ms=INT, detail=TEXT)))
PROMPT = """Describe only concrete visible objects, framing, distinguishing details and verbatim
legible words. One observation per important scene. For stills use time_ms=-1. For supplied
frames use exactly the supplied millisecond timestamps in file order. For original video give
master-relative milliseconds. Do not infer audience, eligibility, outcomes or unseen events."""


def frames(path, intervals, folder):
    targets = sorted({int(lo+(hi-lo)*fraction) for lo,hi in intervals for fraction in (.18,.52,.84)})
    if not targets:
        targets = [0]
    if sys.platform=='darwin' and shutil.which('swift'):
        subprocess.run(['swift',str(Path(__file__).with_name('frames.swift')),str(path),
                        str(folder),*map(str,targets)],check=True,capture_output=True,timeout=150)
    elif shutil.which('ffmpeg'):
        for pos in targets:
            subprocess.run(['ffmpeg','-loglevel','error','-ss',str(pos/1000),'-i',str(path),
                            '-frames:v','1',str(folder/f'{pos}.jpg')],check=True,timeout=60)
    else:
        raise RuntimeError('Install ffmpeg for Codex video sampling or use Gemini video input.')
    files = sorted(folder.glob('*.jpg'),key=lambda x:int(x.stem))
    if not files:
        raise ValueError('Video decoding returned no frames')
    return files


TRANSCRIBE = """Read this still again, line by line. Transcribe all visible headings, fine
print, qualifiers and interface labels verbatim, including low-contrast text. Describe the
layout. Omit unreadable words. Use time_ms=-1. Do not infer any missing content."""


def observe(models, path, intervals, reread=False):
    is_video = path.suffix.lower()=='.mp4'
    with TemporaryDirectory() as folder:
        files = [path]
        times = []
        if is_video and models.mode=='codex':
            key = hashlib.sha256(path.read_bytes()+repr(intervals).encode()+b'frames-v1').hexdigest()
            saved = models.cache.parent/'frames'/key
            if not saved.is_dir():
                frames(path,intervals,Path(folder))
                saved.parent.mkdir(exist_ok=True,parents=True)
                shutil.copytree(folder,saved)
            files = sorted(saved.glob('*.jpg'),key=lambda x:int(x.stem))
            times = [int(x.stem) for x in files]
        data = dict(kind='video' if is_video else 'image',frame_times_ms=times)
        if reread:
            if is_video:
                return
            result = models.ask('transcribe',TRANSCRIBE,data,MEDIA,files)
        else:
            result = models.ask('media',PROMPT,data,MEDIA,files)
        for point in result['observations']:
            ms = point['time_ms']
            if not point['detail'].strip() or (times and ms not in times):
                continue
            if is_video and (ms<0 or (intervals and not any(lo<=ms<hi for lo,hi in intervals))):
                continue
            if not is_video and ms!=-1:
                continue
            yield point


def collect(trace, models, wanted, reread=False):
    observations = {}
    for d in trace['deliveries']:
        did = d['delivery_id']
        if did not in wanted:
            continue
        intervals = [(s['segment_start_ms'],s['segment_end_ms']) for s in d['video_segment_metrics']]
        observations[did] = []
        for card,relative in enumerate(d['ad']['media_path'].splitlines(),1):
            path = (DATA/relative).resolve()
            if not path.is_relative_to((DATA/'media').resolve()) or path.suffix.lower() not in ('.mp4','.jpg','.png','.jpeg'):
                raise ValueError('Invalid catalog media path')
            for item in observe(models,path,intervals,reread):
                ms = item['time_ms']
                sources = [s['segment_report_id'] for s in d['video_segment_metrics']
                           if s['segment_start_ms']<=ms<s['segment_end_ms']]
                observations[did].append(dict(item,card=card,segments=sources))
    return observations
