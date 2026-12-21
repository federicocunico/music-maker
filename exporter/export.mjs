// Writes score.json as a Guitar Pro file, or reads a .gp file back as JSON.
//
//   node export.mjs write SCORE.json OUT.gp [AUDIO]
//   node export.mjs read FILE.gp
//   node export.mjs attach FILE.gp VERSION.json AUDIO OUT.gp   adds the recording to an edited tab
import fs from "node:fs";
import * as alphaTab from "@coderline/alphatab";

const { model, exporter, importer } = alphaTab;
const TUPLETS = { 3: 2 };
const TICK = 80; // alphaTab counts 960 ticks in a quarter note, the pipeline 12

// Notes refer to drum sounds by their index in the track's own list, so the list
// must be explicit. The AlphaTex importer is the public way to obtain the sounds.
// It also restarts alphaTab's internal ids, so it must run before a score is built.
const DRUMS = [36, 38, 42, 46, 43, 47, 50, 49, 51];
function drumArticulations() {
  const tex = new importer.AlphaTexImporter();
  tex.initFromString(
    `\\track \\staff {score} \\instrument percussion \\articulation defaults :1 ${DRUMS.join(" | ")}`,
    new alphaTab.Settings(),
  );
  return tex.readScore().tracks[0].percussionArticulations;
}

function buildNote(data, track) {
  const note = new model.Note();
  note.isTieDestination = data.tie;
  if (track.percussion) {
    note.percussionArticulation = DRUMS.indexOf(data.percussion);
  } else if (track.strings) {
    note.string = data.string + 1; // both count from the lowest string
    note.fret = data.fret;
  } else {
    note.octave = Math.floor(data.pitch / 12);
    note.tone = data.pitch % 12;
  }
  return note;
}

function buildBeat(data, track) {
  const beat = new model.Beat();
  beat.duration = data.value;
  beat.dots = data.dots;
  if (data.tuplet) {
    beat.tupletNumerator = data.tuplet;
    beat.tupletDenominator = TUPLETS[data.tuplet];
  }
  for (const note of data.notes) beat.addNote(buildNote(note, track));
  return beat;
}

function clefFor(track) {
  if (track.percussion) return model.Clef.Neutral;
  if (track.kind === "bass" || track.kind === "trombone") return model.Clef.F4;
  return model.Clef.G2;
}

function buildTrack(data, index, drumSounds) {
  const track = new model.Track();
  track.name = data.name;
  track.shortName = data.name.slice(0, 10);
  track.playbackInfo.program = data.program;
  const channel = data.percussion ? 9 : [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15][index % 15];
  track.playbackInfo.primaryChannel = channel;
  track.playbackInfo.secondaryChannel = channel;
  if (data.percussion) track.percussionArticulations = drumSounds;
  track.ensureStaveCount(1);
  const staff = track.staves[0];
  staff.isPercussion = data.percussion;
  staff.showTablature = Boolean(data.strings);
  staff.showStandardNotation = true;
  staff.stringTuning = new model.Tuning("", data.strings ? [...data.strings].reverse() : [], false);
  if (data.strings) staff.displayTranspositionPitch = -12; // guitar and bass are written an octave up
  for (const beats of data.bars) {
    const bar = new model.Bar();
    bar.clef = clefFor(data);
    const voice = new model.Voice();
    for (const beat of beats) voice.addBeat(buildBeat(beat, data));
    bar.addVoice(voice);
    staff.addBar(bar);
  }
  return track;
}

function buildScore(data) {
  const drumSounds = drumArticulations();
  const score = new model.Score();
  score.title = data.title;
  score.tab = "music-maker";
  data.tempos.forEach((tempo, i) => {
    const bar = new model.MasterBar();
    bar.timeSignatureNumerator = data.beats_per_bar;
    bar.timeSignatureDenominator = 4;
    if (i === 0 || tempo !== data.tempos[i - 1]) {
      bar.tempoAutomations.push(model.Automation.buildTempoAutomation(false, 0, tempo, 2));
    }
    score.addMasterBar(bar);
  });
  data.tracks.forEach((track, i) => score.addTrack(buildTrack(track, i, drumSounds)));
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

function drumPitch(track, note) {
  return track.percussionArticulations[note.percussionArticulation]?.outputMidiNumber ?? -1;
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

function read(path) {
  const score = load(path);
  return {
    title: score.title,
    bars: score.masterBars.length,
    beats_per_bar: score.masterBars[0].timeSignatureNumerator,
    bar_ticks: score.masterBars.map((bar) => bar.calculateDuration() / TICK),
    tempos: tempos(score),
    audio_bytes: score.backingTrack?.rawAudioFile?.length ?? 0,
    sync_ms: score.exportFlatSyncPoints().map((p) => p.millisecondOffset),
    tracks: score.tracks.map((track) => {
      const staff = track.staves[0];
      return {
        name: track.name,
        program: track.playbackInfo.program,
        percussion: staff.isPercussion,
        strings: staff.isPercussion || !staff.showTablature ? null : [...staff.tuning].reverse(),
        bars: staff.bars.map((bar) =>
          bar.voices[0].beats.map((beat) => ({
            value: beat.duration,
            dots: beat.dots,
            tuplet: beat.hasTuplet ? beat.tupletNumerator : 0,
            start: beat.playbackStart / TICK,
            ticks: beat.playbackDuration / TICK,
            notes: beat.notes.map((note) => ({
              tie: note.isTieDestination,
              ...(staff.isPercussion
                ? { percussion: drumPitch(track, note) }
                : {
                    pitch: note.realValueWithoutHarmonic,
                    // Strings count from the lowest, starting at 0, as in the score.
                    ...(staff.showTablature ? { string: note.string - 1, fret: note.fret } : {}),
                  }),
            })),
          })),
        ),
      };
    }),
  };
}

const [command, ...args] = process.argv.slice(2);
if (command === "write") write(...args);
else if (command === "read") process.stdout.write(JSON.stringify(read(...args)));
else if (command === "attach") attach(...args);
else throw new Error("Use: write, read or attach. The first lines of this file explain them.");
