"""Lossless MP4 remux without source descriptive metadata."""
import sys
import av

def clean_video(source,target):
    with av.open(source) as original,av.open(target,'w',format='mp4',options={'movflags':'+faststart','fflags':'+bitexact'}) as output:
        streams={}
        for stream in original.streams:
            if stream.type in ('video','audio'):
                copy=output.add_stream_from_template(stream)
                copy.metadata.clear();streams[stream.index]=copy
        if not any(s.type=='video' for s in streams.values()): raise ValueError('No video stream')
        output.metadata.clear()
        for packet in original.demux():
            if packet.stream.index not in streams or packet.dts is None:continue
            packet.stream=streams[packet.stream.index]
            output.mux(packet)

if __name__=='__main__':clean_video(sys.argv[1],sys.argv[2])
