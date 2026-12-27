// Writes score.json as a Guitar Pro file, or reads a .gp file back as JSON.
//
//   node export.mjs write SCORE.json OUT.gp [AUDIO]
//   node export.mjs read FILE.gp
//   node export.mjs attach FILE.gp VERSION.json AUDIO OUT.gp   adds the recording to an edited tab
import fs from "node:fs";
import * as alphaTab from "@coderline/alphatab";

const { model, exporter, importer } = alphaTab;
const TUPLETS = { 3: 2, 5: 4, 6: 4, 7: 4, 9: 8 };
const TICK = 80; // alphaTab counts 960 ticks in a quarter note, the pipeline 12
const WHOLE = 48; // a whole note in ticks of the pipeline
// Rests by their length in ticks: value and dots.
const RESTS = { 48: [1, 0], 36: [2, 1], 24: [2, 0], 18: [4, 1], 12: [4, 0], 9: [8, 1], 6: [8, 0], 3: [16, 0], 1.5: [32, 0] };
const TREMOLO = [8, 16, 32]; // a tremolo of n strokes, starting from one

// The signs of a sheet: our name, the field of alphaTab, and what each value is called there.
const NOTE_SIGNS = [
  ["dead", "isDead"],
  ["ghost", "isGhost"],
  ["palm", "isPalmMute"],
  ["ring", "isLetRing"],
  ["staccato", "isStaccato"],
  ["legato", "isHammerPullOrigin"],
  ["accent", "accentuated", { 1: model.AccentuationType.Normal, 2: model.AccentuationType.Heavy }],
  ["vibrato", "vibrato", { 1: model.VibratoType.Slight, 2: model.VibratoType.Wide }],
  [
    "harmonic",
    "harmonicType",
    {
      natural: model.HarmonicType.Natural,
      artificial: model.HarmonicType.Artificial,
      pinch: model.HarmonicType.Pinch,
      tap: model.HarmonicType.Tap,
      semi: model.HarmonicType.Semi,
      feedback: model.HarmonicType.Feedback,
    },
  ],
  [
    "slide",
    "slideOutType",
    {
      next: model.SlideOutType.Shift,
      legato: model.SlideOutType.Legato,
      out_up: model.SlideOutType.OutUp,
      out_down: model.SlideOutType.OutDown,
    },
  ],
  ["slide_in", "slideInType", { below: model.SlideInType.IntoFromBelow, above: model.SlideInType.IntoFromAbove }],
];
const BEAT_SIGNS = [
  ["slap", "slap"],
  ["pop", "pop"],
  ["stroke", "pickStroke", { up: model.PickStroke.Up, down: model.PickStroke.Down }],
  ["brush", "brushType", { up: model.BrushType.BrushUp, down: model.BrushType.BrushDown }],
  ["fade", "fade", { in: model.FadeType.FadeIn, out: model.FadeType.FadeOut, swell: model.FadeType.VolumeSwell }],
];

// Notes refer to drum sounds by their index in the track's own list, so the list
// must be explicit. The AlphaTex importer is the public way to obtain the sounds.
// It also restarts alphaTab's internal ids, so it must run before a score is built.
const DRUMS = [36, 38, 42, 46, 43, 47, 50, 49, 51];
// All the sounds of Guitar Pro, by its own numbers and in its own order.
const ALL_DRUMS = [
  38, 37, 91, 42, 92, 46, 44, 35, 36, 50, 48, 47, 45, 43, 93, 51, 53, 94, 55, 95, 52, 96, 49, 97, 57, 98, 99, 100,
  56, 101, 102, 103, 77, 76, 60, 104, 105, 61, 106, 107, 66, 65, 68, 67, 64, 108, 109, 63, 110, 62, 72, 71, 73, 74,
  86, 87, 54, 111, 112, 113, 79, 78, 58, 81, 80, 114, 115, 116, 69, 117, 85, 75, 70, 118, 119, 120, 82, 122, 84, 123,
  83, 124, 125, 39, 40, 31, 41, 59, 126, 127, 29, 30, 33, 34,
];
function drumArticulations(drums) {
  const tex = new importer.AlphaTexImporter();
  tex.initFromString(
    `\\track \\staff {score} \\instrument percussion \\articulation defaults :1 ${drums.join(" | ")}`,
    new alphaTab.Settings(),
  );
  return tex.readScore().tracks[0].percussionArticulations;
}

function setSigns(target, data, signs) {
  for (const [name, field, values] of signs) {
    if (!data[name]) continue;
    target[field] = values ? values[data[name]] : true;
    if (target[field] === undefined) throw new Error(`${name} cannot be "${data[name]}".`);
  }
}

function signsOf(source, signs) {
  const found = {};
  for (const [name, field, values] of signs) {
    if (!values && source[field]) found[name] = true;
    const value = values && Object.keys(values).find((key) => values[key] === source[field]);
    if (value) found[name] = Number(value) || value;
  }
  return found;
}

// A bend that stays at one height at its start or end says so with its first or last point alone:
// with a point more, alphaTab takes the bend for a longer one.
function bendPoints(points) {
  const kept = [...points];
  while (kept.length > 2 && kept.at(-1)[1] === kept.at(-2)[1]) kept.pop();
  while (kept.length > 2 && kept[0][1] === kept[1][1]) kept.shift();
  return kept.map(([place, height]) => new model.BendPoint(place, height));
}

function drumIndex(data, sounds) {
  const drum = data.drum ?? data.percussion;
  const index = sounds.findIndex((sound) => sound.id === drum);
  if (index < 0) throw new Error(`Guitar Pro has no drum sound number ${drum}.`);
  return index;
}

function buildNote(data, track, sounds) {
  const note = new model.Note();
  note.isTieDestination = data.tie;
  if (track.percussion) {
    note.percussionArticulation = drumIndex(data, sounds);
  } else if (track.strings) {
    note.string = data.string + 1; // both count from the lowest string
    note.fret = data.fret;
  } else {
    note.octave = Math.floor(data.pitch / 12);
    note.tone = data.pitch % 12;
  }
  setSigns(note, data, NOTE_SIGNS);
  // Guitar Pro needs a place for every harmonic; most are an octave up.
  if (data.harmonic) note.harmonicValue = data.harmonic_at ?? (data.harmonic === "natural" ? data.fret : 12);
  for (const point of bendPoints(data.bend ?? [])) note.addBendPoint(point);
  return note;
}

function buildBeat(data, track, sounds) {
  const beat = new model.Beat();
  beat.duration = data.value;
  beat.dots = data.dots;
  if (data.tuplet) {
    beat.tupletNumerator = data.tuplet;
    beat.tupletDenominator = TUPLETS[data.tuplet];
  }
  if (data.grace) beat.graceType = model.GraceType.BeforeBeat;
  setSigns(beat, data, BEAT_SIGNS);
  beat.tap = data.notes.some((note) => note.tap); // of the whole beat in alphaTab
  if (data.tremolo) {
    beat.tremoloPicking = new model.TremoloPickingEffect();
    beat.tremoloPicking.marks = TREMOLO.indexOf(data.tremolo) + 1;
  }
  for (const point of bendPoints(data.bar ?? [])) beat.addWhammyBarPoint(point);
  for (const note of data.notes) beat.addNote(buildNote(note, track, sounds));
  return beat;
}

// A rest printed as a whole one lasts the bar, whatever its time, where Guitar Pro would count four quarters.
function isWholeBarRest([beat, ...more], full) {
  return !more.length && beat && !beat.notes.length && beat.value === 1 && !beat.dots && full !== WHOLE;
}

function restsFor(full) {
  const rests = [];
  const lengths = Object.keys(RESTS).map(Number).sort((a, b) => b - a);
  for (let left = full; left > 0; left -= rests.at(-1).ticks) {
    const ticks = lengths.find((length) => length <= left);
    if (!ticks) break;
    rests.push({ value: RESTS[ticks][0], dots: RESTS[ticks][1], ticks, notes: [] });
  }
  return rests;
}

// A bar without this voice has no beats. alphaTab wants one all the same, marked as empty.
function buildVoice(beats, full, track, sounds) {
  const voice = new model.Voice();
  const written = isWholeBarRest(beats, full) ? restsFor(full) : beats;
  for (const beat of written) voice.addBeat(buildBeat(beat, track, sounds));
  if (!written.length) {
    voice.addBeat(new model.Beat());
    voice.beats[0].isEmpty = true;
  }
  return voice;
}

function clefFor(track) {
  if (track.percussion) return model.Clef.Neutral;
  if (track.kind === "bass" || track.kind === "trombone") return model.Clef.F4;
  return model.Clef.G2;
}

// Only a sheet says the `keys` of the bars, for all tracks, and the `clefs` of each staff.
function buildStaff(staff, data, track, clef, { lengths, keys, sounds }) {
  staff.isPercussion = track.percussion;
  staff.showTablature = Boolean(track.strings);
  staff.showStandardNotation = true;
  staff.stringTuning = new model.Tuning("", track.strings ? [...track.strings].reverse() : [], false);
  staff.capo = track.capo ?? 0;
  if (track.strings) staff.displayTranspositionPitch = -12; // guitar and bass are written an octave up
  data.bars.forEach((beats, i) => {
    const bar = new model.Bar();
    bar.clef = data.clefs ? model.Clef[data.clefs[i]] : clef;
    if (keys) bar.keySignature = keys[i];
    bar.addVoice(buildVoice(beats.length ? beats : restsFor(lengths[i]), lengths[i], track, sounds));
    for (const voice of data.voices ?? []) bar.addVoice(buildVoice(voice[i] ?? [], lengths[i], track, sounds));
    staff.addBar(bar);
  });
}

// What XML has no way to say, and what alphaTab puts names between. stages/export.py passes over the same.
const plain = (text) => text.replace(/]]>|[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g, "");

function buildTrack(data, index, song) {
  const track = new model.Track();
  track.name = plain(data.name);
  track.shortName = [...track.name].slice(0, 10).join(""); // by letters: some take two places
  track.playbackInfo.program = data.program;
  const channel = data.percussion ? 9 : [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15][index % 15];
  track.playbackInfo.primaryChannel = channel;
  track.playbackInfo.secondaryChannel = channel;
  if (data.percussion) track.percussionArticulations = song.sounds;
  track.ensureStaveCount(data.lower ? 2 : 1);
  buildStaff(track.staves[0], data, data, clefFor(data), song);
  if (data.lower) buildStaff(track.staves[1], data.lower, data, model.Clef.F4, song);
  return track;
}

function mark(bar, data) {
  if (data.repeat_start) bar.isRepeatStart = true;
  if (data.repeat_end) bar.repeatCount = data.repeat_end;
  for (const ending of data.endings ?? []) bar.alternateEndings |= 1 << (ending - 1);
  if (data.double) bar.isDoubleBar = true;
  if (data.section) {
    bar.section = new model.Section();
    bar.section.text = plain(data.section);
  }
}

function marksOf(score) {
  return score.masterBars
    .map((bar) => ({
      bar: bar.index,
      ...(bar.isRepeatStart ? { repeat_start: true } : {}),
      ...(bar.isRepeatEnd ? { repeat_end: bar.repeatCount } : {}),
      ...(bar.alternateEndings ? { endings: endingsOf(bar.alternateEndings) } : {}),
      ...(bar.isDoubleBar ? { double: true } : {}),
      ...(bar.section ? { section: bar.section.text } : {}),
    }))
    .filter((found) => Object.keys(found).length > 1);
}

function endingsOf(bits) {
  return [1, 2, 3, 4, 5, 6, 7, 8].filter((ending) => bits & (1 << (ending - 1)));
}

function buildScore(data) {
  const sounds = drumArticulations(data.source === "sheet" ? ALL_DRUMS : DRUMS);
  const times = data.times ?? data.tempos.map(() => [data.beats_per_bar, 4]);
  const song = { sounds, keys: data.keys, lengths: times.map(([beats, unit]) => (WHOLE * beats) / unit) };
  const score = new model.Score();
  score.title = plain(data.title);
  score.tab = "music-maker";
  data.tempos.forEach((tempo, i) => {
    const bar = new model.MasterBar();
    [bar.timeSignatureNumerator, bar.timeSignatureDenominator] = times[i];
    if (i === 0 || tempo !== data.tempos[i - 1]) {
      bar.tempoAutomations.push(model.Automation.buildTempoAutomation(false, 0, tempo, 2));
    }
    score.addMasterBar(bar);
  });
  for (const found of data.marks ?? []) mark(score.masterBars[found.bar], found);
  data.tracks.forEach((track, i) => score.addTrack(buildTrack(track, i, song)));
  return score;
}

function write(scorePath, outPath, audioPath) {
  const data = JSON.parse(fs.readFileSync(scorePath, "utf8"));
  const settings = new alphaTab.Settings();
  const score = buildScore(data);
  score.finish(settings);
  if (audioPath) {
    score.backingTrack = new model.BackingTrack();
    score.backingTrack.rawAudioFile = new Uint8Array(fs.readFileSync(audioPath));
    score.applyFlatSyncPoints(
      data.tempos.map((_, i) => ({
        barIndex: i,
        barPosition: 0,
        barOccurence: 0,
        millisecondOffset: Math.round(data.bar_times[i] * 1000),
      })),
    );
  }
  fs.writeFileSync(outPath, new exporter.Gp7Exporter().export(score, settings));
}

function drumOf(track, note) {
  const sound = track.percussionArticulations[note.percussionArticulation];
  return { percussion: sound?.outputMidiNumber ?? -1, drum: sound?.id ?? -1 };
}

function load(path) {
  const bytes = new Uint8Array(fs.readFileSync(path));
  return importer.ScoreLoader.loadScoreFromBytes(bytes, new alphaTab.Settings());
}

function attach(path, versionPath, audioPath, outPath) {
  const score = load(path);
  score.backingTrack = new model.BackingTrack();
  score.backingTrack.rawAudioFile = new Uint8Array(fs.readFileSync(audioPath));
  score.applyFlatSyncPoints(JSON.parse(fs.readFileSync(versionPath, "utf8")).sync);
  fs.writeFileSync(outPath, new exporter.Gp7Exporter().export(score, new alphaTab.Settings()));
}

// Tempo of every bar: a bar without its own keeps the one before it.
function tempos(score) {
  let tempo = score.tempo;
  return score.masterBars.map((bar) => (tempo = bar.tempoAutomations[0]?.value ?? tempo));
}

const pointsOf = (points) => points.map((point) => [point.offset, point.value]);

function readNote(note, staff) {
  return {
    tie: note.isTieDestination,
    ...(staff.isPercussion
      ? drumOf(staff.track, note)
      : {
          pitch: note.realValueWithoutHarmonic,
          // Strings count from the lowest, starting at 0, as in the score.
          ...(staff.showTablature ? { string: note.string - 1, fret: note.fret } : {}),
        }),
    ...signsOf(note, NOTE_SIGNS),
    ...(note.beat.tap ? { tap: true } : {}),
    ...(note.harmonicType ? { harmonic_at: note.harmonicValue } : {}),
    ...(note.hasBend ? { bend: pointsOf(note.bendPoints) } : {}),
  };
}

// A grace note has the time it is played at and the note before is shorter for it, as it sounds.
function readBeat(beat, staff) {
  return {
    value: beat.duration,
    dots: beat.dots,
    tuplet: beat.hasTuplet ? beat.tupletNumerator : 0,
    start: beat.playbackStart / TICK,
    ticks: beat.playbackDuration / TICK,
    ...(beat.graceType ? { grace: true } : {}),
    ...signsOf(beat, BEAT_SIGNS),
    ...(beat.isTremolo ? { tremolo: TREMOLO[beat.tremoloPicking.marks - 1] } : {}),
    ...(beat.hasWhammyBar ? { bar: pointsOf(beat.whammyBarPoints) } : {}),
    notes: beat.notes.map((note) => readNote(note, staff)),
  };
}

// The first voice as `bars`, and the further ones that have something to say.
function readStaff(staff) {
  const voices = [0, 1, 2, 3].map((v) =>
    staff.bars.map((bar) => {
      const voice = bar.voices[v];
      return !voice || (v && voice.isEmpty) ? [] : voice.beats.map((beat) => readBeat(beat, staff));
    }),
  );
  while (voices.length > 1 && !voices.at(-1).some((bar) => bar.length)) voices.pop();
  const [bars, ...further] = voices;
  return { bars, ...(further.length ? { voices: further } : {}), clefs: staff.bars.map((bar) => model.Clef[bar.clef]) };
}

function readTrack(track) {
  const [staff, lower] = track.staves;
  return {
    name: track.name,
    program: track.playbackInfo.program,
    percussion: staff.isPercussion,
    strings: staff.isPercussion || !staff.showTablature ? null : [...staff.tuning].reverse(),
    capo: staff.capo,
    ...readStaff(staff),
    ...(lower ? { lower: readStaff(lower) } : {}),
  };
}

function read(path) {
  const score = load(path);
  return {
    title: score.title,
    bars: score.masterBars.length,
    beats_per_bar: (score.masterBars[0].timeSignatureNumerator * 4) / score.masterBars[0].timeSignatureDenominator,
    bar_ticks: score.masterBars.map((bar) => bar.calculateDuration() / TICK),
    times: score.masterBars.map((bar) => [bar.timeSignatureNumerator, bar.timeSignatureDenominator]),
    keys: score.tracks[0].staves[0].bars.map((bar) => bar.keySignature),
    marks: marksOf(score),
    tempos: tempos(score),
    audio_bytes: score.backingTrack?.rawAudioFile?.length ?? 0,
    sync_ms: score.exportFlatSyncPoints().map((p) => p.millisecondOffset),
    tracks: score.tracks.map(readTrack),
  };
}

const [command, ...args] = process.argv.slice(2);
if (command === "write") write(...args);
else if (command === "read") process.stdout.write(JSON.stringify(read(...args)));
else if (command === "attach") attach(...args);
else throw new Error("Use: write, read or attach. The first lines of this file explain them.");
