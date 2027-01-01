# DiaDoris 0.2

[Deutsch](README_DE.md)

Arrange photos and clips on the timeline and add titles and audio to create a slide show.

## Requirements and startup

Extract the entire package into a writable folder. On Windows, run `DiaDoris.exe`.

## First steps

FFmpeg and the Windows Blu-ray 3D tools are included. Processing is local. The application
does not download components or require an account.

Open `examples/Example.dido` for an editable demonstration made from original
calibration graphics and a quiet calibration tone. Add media files to Track 1;
normal images default to 2D, while explicit `_sbs`, `-lr`, `-rl`, JPS and PNS
sources default to Full-SBS. Unmarked JPS/PNS files assume the right view comes first, as in
TransCora; an explicit filename marker takes precedence. Established TransCora
Full/Half SBS/OU filename markers are also recognized. Check **Source layout**
and **Swap L/R** in Properties.

Track 1 determines the show duration. Photo transitions are centered on nominal
image boundaries: three eight-second images remain 24 seconds, including
transitions. Titles and the two audio tracks have stable image anchors, offsets
and independent fades. Clips extending beyond the final main image are truncated.

Videos on Track 1 have source trims, unchanged playback speed and adjustable
original audio. Video boundaries use cuts in this test version; video/audio fades
can be placed inside the selected range. No artificial file-size or clip-length
limit is imposed. Sources must be ordinary SDR video: 2D or packed SBS/OU.
HDR conversion and MVC/MV-HEVC video input are outside this initial importer.

## Controls

### Titles, audio and output

- Text and graphics remain editable, including position, scale and stereo depth.
  A title can use transparency, a solid colour, one of twelve gradients or an image
  background. PNG transparency is retained through composition.
- Safe area, grids (3/4/6/9/12), mouse alignment and exact pixel keyboard steps
  support title layout. F1 explains the applicable shortcuts.
- Clip gains are in dB. Selected Audio 2 clips can lower Audio 1. The meter shows
  stereo sample peaks on a real -60 to 0 dBFS scale; click to clear held peaks.
- Export presets cover Full/Half SBS/OU, anaglyphs and Windows Blu-ray 3D.
  Video bitrates are shown in Mbit/s. The default is Full-SBS with 1920 × 1080
  pixels per view, H.264 MP4 at 20 Mbit/s, AAC-LC stereo at 48 kHz/320 kbit/s.
- All 17 TransCora matrix/pipeline anaglyph methods are reused. CIELAB is not an
  export option. Blu-ray ISO/M2TS uses the inherited TransCora MVC path.
- `.dido` projects reference source media. ZIP backup includes referenced media,
  uses content hashes to avoid collisions, and does not modify the working project.

Preview is reduced in resolution. Final rendering uses source media and the same
composition/timing model; video is encoded lossily only at the final output stage.
Blu-ray preparation uses a temporary lossless intermediate and needs additional
disk space. Preview preparation uses temporary uncompressed audio files.

### Test-version boundaries

This first version needs practical testing with real projects and event players.
There is no zoom animation. Fonts must be installed on the machine opening a
project; optional font embedding is not implemented. Automatic source-layout
detection is conservative. Frame rate conversion repeats/drops whole stereo
frames; it does not synthesize motion. No real-time performance guarantee is made.

## Input and output

For Full-SBS photos with an odd width, only the center column is omitted. Both views keep their outer edges and have equal widths.

Projects use `.dido`. For video export check source layout, output format and audio together.

## Settings and data

Personal settings are stored in `settings.json`. Recovery uses `recovery.dido`. Save the show as a separate `.dido` project and keep its media files. Back up the settings in the previous user folder `StereoTools/DiaDoris` before switching.

## Keyboard shortcuts

Use Tab and Shift+Tab to move between controls. Space toggles a focused checkbox. F1 opens the controls guide.

## Troubleshooting

If output is missing, check the destination path and free space first.

## Licenses and sources

The original program code and documentation use the [MIT license](LICENSE.txt). Third-party components and models retain their respective terms.

See `licenses/` for notices.

[Project page](https://github.com/muelli1975/DiaDoris)
