"""Fit an endpoint image to the video canvas, preserving aspect ratio."""
import io,sys
from PIL import Image,ImageOps

def fit_pixels(image,width,height,mode):
    image=ImageOps.exif_transpose(image).convert('RGBA')
    background=Image.new('RGBA',image.size,(0,0,0,255))
    background.alpha_composite(image)
    image=background.convert('RGB')
    if mode=='cover':
        return ImageOps.fit(image,(width,height),method=Image.Resampling.LANCZOS,centering=(.5,.5))
    if mode=='contain':
        resized=ImageOps.contain(image,(width,height),method=Image.Resampling.LANCZOS)
        output=Image.new('RGB',(width,height),'black')
        output.paste(resized,((width-resized.width)//2,(height-resized.height)//2))
        return output
    raise ValueError('Unknown frame fit mode')


def fit_image(raw,width,height,mode):
    with Image.open(io.BytesIO(raw)) as source:
        image=fit_pixels(source,width,height,mode)
        output=io.BytesIO();image.save(output,format='PNG');return output.getvalue()


def fit_video(raw,width,height,mode):
    import av
    from fractions import Fraction
    with av.open(io.BytesIO(raw)) as source:
        if not source.streams.video: raise ValueError('Guide has no video stream')
        stream=source.streams.video[0]
        if (stream.width,stream.height)==(width,height): return raw
        output=io.BytesIO()
        with av.open(output,'w',format='mp4') as target:
            encoder=target.add_stream('libx264',rate=24)
            encoder.width,encoder.height,encoder.pix_fmt=width,height,'yuv420p'
            encoder.options={'crf':'16','preset':'fast'}
            count=0
            for original in source.decode(video=0):
                image=fit_pixels(original.to_image(),width,height,mode)
                frame=av.VideoFrame.from_image(image)
                frame.pts,frame.time_base=count,Fraction(1,24)
                for packet in encoder.encode(frame):target.mux(packet)
                count+=1
            if not count: raise ValueError('Guide has no frames')
            for packet in encoder.encode():target.mux(packet)
        return output.getvalue()


if __name__=='__main__':
    video=sys.argv[1]=='--video'
    args=sys.argv[2:] if video else sys.argv[1:]
    fit=fit_video if video else fit_image
    sys.stdout.buffer.write(fit(sys.stdin.buffer.read(),int(args[0]),int(args[1]),args[2]))
