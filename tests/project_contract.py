"""Compare a real .dido written by 0.1 with the extracted 0.2 program modules."""
from pathlib import Path
from dataclasses import asdict
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import wave
from unittest.mock import patch

base = Path(__file__).resolve().parents[1]
folder = base / "project-check"
source = folder / "Vier Spuren Ä.dido"
tracks = ("slides", "overlays", "audio1", "audio2")
profile = sys.argv[1]
if profile == "run":
    from ui_display import scale
    folder.mkdir()
    from ui_evidence import checked, digest
    archive,=Path("ui-package").glob("*.zip")
    binary = digest(base/"extracted/DiaDoris/DiaDoris.exe")
    if len(sys.argv) == 5 and sys.argv[2] == "--replay":
        # package_sources checked the original run on this branch before extraction.
        from ui_evidence import describe
        build = json.loads(archive.with_name("build.json").read_text(encoding="utf-8-sig"))
        assert build["app"] == "DiaDoris" and build["version"] == "0.2"
        assert build["repository"] == "muelli1975/DiaDoris" and build["platform"] == "Windows_x64"
        assert (build["run"],build["archive_sha256"]) == tuple(sys.argv[3:])
        assert describe(archive,build) == build and build["exe_sha256"] == binary
        print("PROJECT REPLAY",build)
    else:
        build=checked(archive,"DiaDoris","0.2",binary)
    assert build["mode"]=="regular"
    (folder/"build.json").write_text(json.dumps(build))
    assert not (base / "previous/tools/ffmpeg").exists()
    shutil.copytree(base / "extracted/DiaDoris/tools/ffmpeg", base / "previous/tools/ffmpeg")
    def check(*args):
        subprocess.run([sys.executable, "-u", __file__, *args], check=True, timeout=165)
    check("previous")
    comparison_failed = False
    try:
        check("candidate")
    except subprocess.CalledProcessError:
        comparison_failed = True
    try:
        for dpi in (96,120,144):
            scale(dpi)
            for lang in ("de","en"):
                check("controls",str(dpi),lang)
    finally:
        scale(96)
    if comparison_failed:
        raise SystemExit("Project parity failed. See the frame-by-frame comparison.")
    sys.exit()

if profile == "previous":
    sys.path.insert(0,str(base / "previous"))
else:
    # Use the shipped code objects and FFmpeg. The external test interpreter
    # supplies third-party dependencies. The regular EXE is also run separately.
    from PyInstaller.archive.readers import CArchiveReader
    dist = base / "extracted/DiaDoris"
    archive = CArchiveReader(str(dist/"DiaDoris.exe")).open_embedded_archive("PYZ.pyz")
    class Shipped:
        def find_spec(self,name,path=None,target=None):
            if name.split(".")[0] in ("diadoris","transcora"):
                assert name in archive.toc, name
                return importlib.util.spec_from_loader(name,self,is_package=archive.toc[name][0] in (1,3))
        def create_module(self,spec):
            return None
        def exec_module(self,mod):
            name=mod.__name__
            mod.__file__=str((dist / "src").joinpath(*name.split(".")))+".py"
            code=archive.extract(name)
            if code is not None:
                exec(code,mod.__dict__)
    sys.meta_path.insert(0,Shipped())

from PIL import Image
from diadoris import __version__
from diadoris.model import Project, Slide, Clip, Title, Element, load_project, save_project
from diadoris.render import Renderer
from diadoris.export import export_project, ExportSettings
from transcora.core.toolchain import Toolchain
assert __version__==("0.1" if profile=="previous" else "0.2"),__version__
tools=Toolchain.find()
assert tools.ffmpeg.is_relative_to(base/"previous" if profile=="previous" else dist)
if profile=="previous":
    p=Project(width=160,height=90,start_fade=0,end_fade=0)
    wav=folder/"Stille.wav"
    with wave.open(str(wav),"wb") as w:
        w.setparams((2,2,48000,0,"NONE",""))
        w.writeframes(bytes(48000*4))
    audio=p.add_resource(wav,"audio")
    for number,colors in enumerate([("red","blue"),("green","purple")],1):
        path=folder/f"Paar {number}.png"
        picture=Image.new("RGB",(320,90),colors[0])
        picture.paste(colors[1],(160,0,320,90))
        picture.save(path)
        res=p.add_resource(path,layout="full_sbs")
        slide=Slide(name=path.stem,resource=res.id,duration=.6,transition="cut",transition_duration=0)
        p.slides.append(slide)
        caption=Title(elements=[Element(text=f"Titel {number}",size=15)])
        p.overlays.append(Clip(anchor=slide.id,name=f"Text {number}",title=caption,hold=.2,fade_in=.1,fade_out=.1))
        for idx,track in enumerate((p.audio1,p.audio2),1):
            track.append(Clip(anchor=slide.id,name=f"Ton {idx} {number}",kind="audio",resource=audio.id,
                              fade_in=0,hold=.3,fade_out=0,offset=.05*idx,gain_db=-idx))
    save_project(p,source)
p=load_project(source)
assert not p.missing()
digest=lambda b:hashlib.sha256(b).hexdigest()
original=digest(source.read_bytes())
if profile!="controls":
    renderer=Renderer(p)
    try:
        eyes=[[digest(v.tobytes()) for v in renderer.frame(t)] for t in (0,.2,.59,.6,.8,1.19)]
        assert all(left!=right for left,right in eyes) and eyes[0]!=eyes[1] and eyes[0]!=eyes[-1]
    finally:
        renderer.close()
    def capture_export(index):
        movie = folder / f"{profile}-{index}.mp4"
        frames = []
        frame = Renderer.frame

        def observe(renderer, t):
            left, right = frame(renderer, t)
            frames.append([t, digest(left.tobytes()), digest(right.tobytes())])
            return left, right

        with patch.object(Renderer, "frame", observe):
            log = export_project(p,movie,ExportSettings(width=160,height=90,quality=True))
        command = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
        assert len(frames) == 36 and "pipe:0" in command and "libx264" in command
        # Only temporary paths differ. The encoder and all flags are compared.
        command = [Path(v).name if str(v).endswith((".f32", ".mp4")) else v for v in command[1:]]
        return movie, frames, command

    # Abort after encoding has started, then reuse precisely the same output path.
    from threading import Event
    from transcora.core.engine import Cancelled
    aborted = folder / f"{profile}-0.mp4"
    token = Event()
    milestones = []
    def interrupt(value):
        milestones.append(value)
        if value > 20:
            token.set()
    settings = ExportSettings(width=160,height=90,quality=True)
    try:
        export_project(p,aborted,settings,token,interrupt)
    except Cancelled:
        assert token.is_set() and 20 < milestones[-1] < 90
    else:
        raise AssertionError("The interrupted export completed")
    assert not aborted.exists() and not list(folder.glob(".diadoris-*"))
    movie, raw, command = capture_export(0)
    assert movie == aborted
    protected = digest(movie.read_bytes())
    try:
        export_project(p,movie,settings)
    except ValueError as error:
        assert "already exists" in str(error)
    else:
        raise AssertionError("Existing output was accepted")
    assert digest(movie.read_bytes())==protected and digest(source.read_bytes())==original
    assert not list(folder.glob(".diadoris-*"))
    print("INTERRUPT RETRY PROTECT",profile,milestones[-1],flush=True)
    assert tools.ffprobe.parent==tools.ffmpeg.parent
    streams = json.loads(subprocess.check_output([str(tools.ffprobe),"-v","error","-of","json",
        "-show_entries","stream=codec_name,codec_type,width,height,sample_rate,channels,avg_frame_rate,color_space,color_transfer,color_primaries",
        str(movie)]))["streams"]
    video,audio_info=streams
    assert (video["codec_name"],video["width"],video["height"],video["avg_frame_rate"])==("h264",320,90,"30/1")
    assert all(video[k]=="bt709" for k in ("color_space","color_transfer","color_primaries"))
    assert (audio_info["codec_name"],audio_info["sample_rate"],audio_info["channels"])==("aac","48000",2)
    print("STREAMS",profile,streams,flush=True)
    def decode(*params):
        return subprocess.check_output([str(tools.ffmpeg),"-v","error","-i",str(movie),*params,"-"])
    rgb=decode("-map","0:v","-f","rawvideo","-pix_fmt","rgb24")
    sound=decode("-map","0:a","-f","s16le")
    assert len(rgb)==36*320*90*3 and sound
    def hashes(payload):
        size = 320 * 90 * 3
        return [digest(payload[i:i+size]) for i in range(0, len(payload), size)]

    data=dict(streams=streams,input=original,project=asdict(p),preview=eyes,frames=36,video=digest(rgb),audio=digest(sound),
              before=raw, decoded=hashes(rgb), encoder=command, ffmpeg=digest(Path(tools.ffmpeg).read_bytes()))
    print("PARITY",__version__,original,eyes,len(rgb),data["video"],len(sound),data["audio"])
    (folder/(profile+".json")).write_text(json.dumps(data,indent=2),encoding="utf-8")
    for index in (1, 2):
        movie, repeated, params = capture_export(index)
        again = decode("-map","0:v","-f","rawvideo","-pix_fmt","rgb24")
        audio = decode("-map","0:a","-f","s16le")
        print("REPEAT", profile, index, digest(again),
              [i for i,(a,b) in enumerate(zip(hashes(again),data["decoded"])) if a != b])
        assert repeated == raw and params == command and audio == sound and again == rgb
    if profile=="candidate":
        previous = json.loads((folder/"previous.json").read_text(encoding="utf-8"))
        for key in ("before", "decoded"):
            print("DIFFERING FRAMES", key, [i for i,(a,b) in enumerate(zip(previous[key],data[key])) if a != b])
        assert data == previous, [key for key in data if data[key] != previous[key]]
    sys.exit()

from project_controls import exercise
exercise(p,source,folder,tracks,int(sys.argv[2]),sys.argv[3])
assert digest(source.read_bytes())==original
