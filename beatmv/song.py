"""Read songs/<slug>/song.toml.

Only the fields of Song differ per song (title, audio, lyrics and their aligner, beats, section times, drum
rule, and the optional ones: style, credit, fades, thumbnail window, bass band, waveform source, translation,
snare rolls); the drawing code is shared. Write times taken from the finished audio, not from the recipe
(Suno does not keep the recipe's lengths).

Paths: files inside song_dir (lyrics / beats / translation) are relative to song_dir; the audio and the work
directory are relative to the repository (~ and absolute paths also work). Audio and outputs stay out of the repo.
"""
import os
import tomllib
from dataclasses import dataclass

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

DRUM_RULES = ("rock", "edm", "trance", "dnb")
LYRICS_ALIGNERS = ("suno", "suno_kana", "whisper", "hybrid")
WAVE_SOURCES = ("mix", "vocals", "off")


@dataclass
class Song:
    slug: str
    title: str
    audio: str
    work_dir: str
    duration: float
    lyrics: str
    lyrics_aligner: str
    beats: str
    drum_rule: str
    perc_label: str
    sections: list[tuple[float, str]]
    choruses: list[tuple[float, float]]
    instrumental: list[tuple[float, float]]
    style: str = "karaoke_blue"  # styles/<name>.json (colours, shared with burn_subs)
    credit: str = "Made with Suno"
    fade_in: float = 0.5
    fade_out: float = 2.5
    thumbnail_window: tuple[float, float] = (0.0, 0.0)
    bass_band: bool = False  # show a bass loudness band under the waveform (needs the Demucs 4-stem split)
    # waveform source: mix = everything but drums, vocals = voice only (needs the 4-stem split), off = no waveform
    # (for a backdrop whose horizon sits where the waveform would cross it)
    wave: str = "mix"
    # brightness of the kick ring, as a multiple of the default (0 hides it, at most 2)
    kick_ring: float = 1.0
    # the snare / percussion lines that open left and right from the centre. Off for a backdrop with no waveform,
    # where the lines stand alone in the picture
    perc_lines: bool = True
    # number of drifting background dots; None keeps the layout's own (140 landscape, 90 portrait). 0 turns them
    # off for a backdrop that brings its own particles (snow falling against dots rising reads as two weathers)
    dots: int | None = None
    # the faint square grid on the background. Off for a backdrop that draws its own scene (a street, a sky),
    # where the grid reads as graph paper over the picture
    grid: bool = True
    # height of the lyrics' centre in the landscape layout, in its 1080 rows; None keeps the layout's own (740). For a
    # backdrop with something to see there (a horizon, a road). [(from s, height), ...] changes it on the way; a line
    # keeps the height it started with. Portrait is not affected
    lyric_y: list[tuple[float, int]] | None = None
    # translation (a text file in song_dir, one line per subtitle line). When set, it is shown under each line
    # and the next-line preview is hidden
    translation: str = ""
    # spans (start s, end s) confirmed by ear as snare rolls: kicks detected inside them are drawn on the
    # percussion row. Candidates come from `beatmv rolls` (or analyze); see drums.kick_runs
    snare_rolls: list[tuple[float, float]] = ()

    def work(self, *parts):
        return os.path.join(self.work_dir, *parts)


def _repo_path(p):
    p = os.path.expanduser(p)
    return p if os.path.isabs(p) else os.path.join(REPO, p)


def _lyric_heights(value):
    """song.toml's lyric_y (one height, or [[from s, height], ...]) as [(from s, height), ...]; None when unset."""
    if value is None:
        return None
    try:
        steps = [(float(t), y) for t, y in (value if isinstance(value, list) else [[0, value]])]
    except (TypeError, ValueError):
        steps = []
    times = [t for t, _ in steps]
    heights_ok = all(type(y) is int and 330 <= y <= 800 for _, y in steps)
    if not steps or times[0] != 0 or times != sorted(set(times)) or not heights_ok:
        raise ValueError("lyric_y must be a whole number from 330 to 800, "
                         f"or [[start s, height], ...] from 0 s on in order: {value!r}")
    return steps


def load(song_dir):
    song_dir = os.path.abspath(song_dir)
    with open(os.path.join(song_dir, "song.toml"), "rb") as f:
        d = tomllib.load(f)

    drum_rule = d["drum_rule"]
    if drum_rule not in DRUM_RULES:
        raise ValueError(f"drum_rule must be one of {DRUM_RULES}: {drum_rule!r}")
    aligner = d["lyrics_aligner"]
    if aligner not in LYRICS_ALIGNERS:
        raise ValueError(f"lyrics_aligner must be one of {LYRICS_ALIGNERS}: {aligner!r}")

    wave = d.get("wave", "mix")
    if wave not in WAVE_SOURCES:
        raise ValueError(f"wave must be one of {WAVE_SOURCES}: {wave!r}")

    style = d.get("style", "karaoke_blue")
    if not os.path.exists(os.path.join(REPO, "styles", f"{style}.json")):
        raise ValueError(f"style not found: styles/{style}.json")

    dots = d.get("dots")
    if dots is not None and (isinstance(dots, bool) or not isinstance(dots, int) or dots < 0):
        raise ValueError(f"dots must be a whole number >= 0: {dots!r}")

    kick_ring = d.get("kick_ring", 1.0)
    if isinstance(kick_ring, bool) or not isinstance(kick_ring, (int, float)) or not 0 <= kick_ring <= 2:
        raise ValueError(f"kick_ring must be a number from 0 to 2: {kick_ring!r}")

    perc_lines = d.get("perc_lines", True)
    if not isinstance(perc_lines, bool):
        raise ValueError(f"perc_lines must be true or false: {perc_lines!r}")

    grid = d.get("grid", True)
    if not isinstance(grid, bool):
        raise ValueError(f"grid must be true or false: {grid!r}")

    lyric_y = _lyric_heights(d.get("lyric_y"))

    duration = float(d["duration"])
    snare_rolls = [(float(a), float(b)) for a, b in d.get("snare_rolls", [])]
    for a, b in snare_rolls:
        if not 0 <= a < b <= duration:
            raise ValueError(f"snare_rolls: each span must satisfy 0 <= start < end <= {duration}: [{a}, {b}]")
    thumb = d.get("thumbnail", {}).get("window", [0.0, duration])
    return Song(
        slug=os.path.basename(song_dir),
        title=d["title"],
        audio=_repo_path(d["audio"]),
        work_dir=_repo_path(d["work_dir"]),
        duration=duration,
        lyrics=os.path.join(song_dir, d.get("lyrics", "lyrics.ass")),
        lyrics_aligner=aligner,
        beats=os.path.join(song_dir, d.get("beats", "beats.json")),
        drum_rule=drum_rule,
        perc_label=d.get("perc_label", "SNARE" if drum_rule in ("rock", "dnb") else "PERC"),
        sections=[(float(t), str(name)) for t, name in d["sections"]],
        choruses=[(float(a), float(b)) for a, b in d["choruses"]],
        instrumental=[(float(a), float(b)) for a, b in d["instrumental"]],
        style=style,
        credit=d.get("credit", "Made with Suno"),
        fade_in=float(d.get("fade_in", 0.5)),
        fade_out=float(d.get("fade_out", 2.5)),
        thumbnail_window=(float(thumb[0]), float(thumb[1])),
        bass_band=bool(d.get("bass_band", False)),
        wave=wave,
        dots=dots,
        grid=grid,
        kick_ring=float(kick_ring),
        perc_lines=perc_lines,
        lyric_y=lyric_y,
        translation=os.path.join(song_dir, d["translation"]) if d.get("translation") else "",
        snare_rolls=snare_rolls,
    )


def load_translation(song, n_lines, sources=None):
    """Read one translation row per subtitle line. Stop if the counts differ (a one-row offset would give
    every line another line's translation).

    An empty row means "no translation for this line" (e.g. a repeated fragment of the line before).

    sources is the (written line per subtitle line, number of written lines) pair `align` stores when Suno sang
    a block again (beatmv.repeats). Then a translation with one row per written line is accepted, and a
    repeated line shows the translation of the line it repeats.
    """
    if not song.translation:
        return None
    with open(song.translation, encoding="utf-8") as f:
        rows = f.read().split("\n")
    # Drop only the final newline. Trailing empty rows (lines with no translation, such as English ones) still count
    if rows and rows[-1] == "":
        rows.pop()
    rows = [r.strip() for r in rows]
    if len(rows) != n_lines and sources is not None:
        lines_of, written = sources
        if len(lines_of) == n_lines and len(rows) == written:
            return [rows[i] for i in lines_of]
    if len(rows) != n_lines:
        raise ValueError(f"{song.translation}: {len(rows)} translation rows for {n_lines} subtitle lines. "
                         "Give exactly one row per line")
    return rows
