"""Non-destructive metadata removal for browser-visible media."""
import hashlib,json,os,struct,subprocess,threading
from pathlib import Path
from storage_paths import DATA_DIR
SETTINGS=DATA_DIR/'media_tools.local.json'
CACHE=DATA_DIR/'media_tools_cache'
LOCK=threading.RLock()
CACHE_LOCK=threading.Lock()

def settings():
    with LOCK:
        value=json.loads(SETTINGS.read_bytes()) if SETTINGS.is_file() else {'remove_metadata':False}
        if not isinstance(value,dict) or not isinstance(value.get('remove_metadata'),bool): raise ValueError('メタデータ削除の設定を確認してください。')
        return {'remove_metadata':value['remove_metadata']}

def configure(body):
    value=body.get('remove_metadata')
    if not isinstance(value,bool): raise ValueError('メタデータ削除の設定が不正です。')
    with LOCK:
        SETTINGS.parent.mkdir(parents=True,exist_ok=True)
        tmp=SETTINGS.with_suffix('.tmp');tmp.write_bytes(json.dumps({'remove_metadata':value}).encode());tmp.replace(SETTINGS)
    return settings()

def clean_png(data):
    keep={b'IHDR',b'PLTE',b'IDAT',b'IEND',b'tRNS',b'gAMA',b'cHRM',b'sRGB',b'iCCP',b'sBIT',b'acTL',b'fcTL',b'fdAT',b'cICP',b'mDCV',b'cLLI'}
    out=bytearray(data[:8]);offset=8;ended=False
    while offset+12<=len(data):
        length=int.from_bytes(data[offset:offset+4],'big');kind=data[offset+4:offset+8];end=offset+12+length
        if end>len(data):raise ValueError('PNG画像が破損しています。')
        if kind in keep:out.extend(data[offset:end])
        offset=end
        if kind==b'IEND':ended=True;break
    if not ended:raise ValueError('PNG画像が破損しています。')
    return bytes(out)

def clean_jpeg(data):
    out=bytearray(data[:2]);offset=2
    while offset<len(data):
        start=offset
        if data[offset]!=255:raise ValueError('JPEG画像が破損しています。')
        while offset<len(data) and data[offset]==255:offset+=1
        if offset>=len(data):raise ValueError('JPEG画像が破損しています。')
        marker=data[offset];offset+=1
        if marker==0xDA:out.extend(data[start:]);return bytes(out)
        if marker==0xD9:out.extend(data[start:offset]);return bytes(out)
        if marker in (0x01,*range(0xD0,0xD9)):out.extend(data[start:offset]);continue
        if offset+2>len(data):raise ValueError('JPEG画像が破損しています。')
        length=int.from_bytes(data[offset:offset+2],'big');end=offset+length
        if length<2 or end>len(data):raise ValueError('JPEG画像が破損しています。')
        payload=data[offset+2:end]
        # Keep only the color interpretation/profile data among application tags.
        keep=not (0xE0<=marker<=0xEF or marker==0xFE) or (marker==0xE2 and payload.startswith(b'ICC_PROFILE\x00')) or (marker==0xEE and payload.startswith(b'Adobe'))
        if keep:out.extend(data[start:end])
        offset=end
    raise ValueError('JPEG画像が破損しています。')

def strip_image(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):return clean_png(data)
    if data.startswith(b'\xff\xd8'):return clean_jpeg(data)
    if data[:4]==b'RIFF' and data[8:12]==b'WEBP':
        out=bytearray(b'WEBP');offset=12
        while offset+8<=len(data):
            kind=data[offset:offset+4];size=int.from_bytes(data[offset+4:offset+8],'little');end=offset+8+size+(size%2)
            if end>len(data):raise ValueError('WebP画像が破損しています。')
            if kind not in (b'EXIF',b'XMP '):
                chunk=bytearray(data[offset:end])
                if kind==b'VP8X' and size:chunk[8]&=~0x0c
                out.extend(chunk)
            offset=end
        return b'RIFF'+struct.pack('<I',len(out))+out
    raise ValueError('この画像形式のメタデータ削除には対応していません。')

def response_image(data,content_type):
    return strip_image(data) if settings()['remove_metadata'] and content_type.split(';')[0] in ('image/png','image/jpeg','image/webp') else data

def clean_video_path(path):
    import video_export
    path=Path(path);stat=path.stat()
    key=hashlib.sha256((str(path.resolve())+':'+str(stat.st_mtime_ns)+':'+str(stat.st_size)).encode()).hexdigest()
    with CACHE_LOCK:
        CACHE.mkdir(parents=True,exist_ok=True)
        target=CACHE/(key+'.mp4')
        if target.is_file():return target
        temporary=CACHE/(key+'.tmp.mp4')
        try:
            result=subprocess.run([video_export.find_python(),str(Path(__file__).with_name('media_tools_worker.py')),str(path),str(temporary)],capture_output=True,timeout=180,**video_export.process_options())
            if result.returncode or not temporary.is_file(): raise ValueError('動画のメタデータを削除できませんでした。'+result.stderr.decode('utf-8',errors='replace')[-400:])
            temporary.replace(target)
        finally:temporary.unlink(missing_ok=True)
        return target
