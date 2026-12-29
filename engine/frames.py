"""
Takes a preview picture out of the video itself, used when the old thumbnail was removed
and the user has not set one of their own.

A few moments are tried (around 3s first) and the first frame that is not plain black,
white or one flat colour wins.
"""
import asyncio
import os
import shutil

from logger import LOGGER

logger = LOGGER(__name__)

MOMENTS = (3, 5, 2, 10, 30, 60, 120)  # seconds
TIMEOUT = 60


def _ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg  # ships its own ffmpeg, so the server needs nothing installed
    return imageio_ffmpeg.get_ffmpeg_exe()


def _score(path):
    """(detail, is it a good picture)"""
    from PIL import Image, ImageStat
    with Image.open(path) as image:
        stat = ImageStat.Stat(image.convert("L").resize((64, 64)))
    mean, detail = stat.mean[0], stat.stddev[0]
    return detail, detail > 12 and 20 < mean < 235


async def _one_frame(ffmpeg, video, second, target):
    process = await asyncio.create_subprocess_exec(
        ffmpeg, "-nostdin", "-loglevel", "error", "-threads", "1",
        "-ss", str(second), "-i", video,  # seeking before -i is instant even for 2 GB
        "-map", "0:V:0", "-frames:v", "1",  # "V": real video only, never an attached picture
        "-vf", "scale=trunc(iw*sar/2)*2:ih,setsar=1", "-q:v", "2", "-y", target,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    try:
        await asyncio.wait_for(process.wait(), TIMEOUT)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    return process.returncode == 0 and os.path.exists(target) and os.path.getsize(target) > 0


async def grab(video, folder, duration=0):
    """Path of a JPEG frame of the video, or None."""
    try:
        ffmpeg = _ffmpeg()
        moments = [s for s in MOMENTS if not duration or s < duration] or [0]
        if 0 not in moments:
            moments.append(0)
        best, best_detail = None, -1.0
        for second in moments:
            target = os.path.join(folder, f"frame_{second}.jpg")
            if not await _one_frame(ffmpeg, video, second, target):
                continue
            detail, good = await asyncio.to_thread(_score, target)
            if good:
                return target
            if detail > best_detail:
                best, best_detail = target, detail
        return best
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.warning(f"Could not take a frame from the video: {e}")
        return None
