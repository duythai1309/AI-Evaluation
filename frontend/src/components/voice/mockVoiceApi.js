const now = Date.now();
const iso = (offsetMinutes = 0) => new Date(now + offsetMinutes * 60_000).toISOString();
const copy = (value) => structuredClone(value);
const uid = (prefix) => `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;

const engine = {
  available: true,
  bin_path: '/Users/demo/jarvis/ear/.build/Jarvis Ear.app/Contents/MacOS/jarvis-ear',
  config: {
    locale: 'en-US',
    wake_words: ['jarvis', 'javis'],
    silence_ms: 800,
    follow_ms: 5000,
  },
  error: null,
};

let clips = [
  {
    id: 'clip-hello', set_id: 'set-smoke', filename: 'jarvis-open-safari.m4a',
    mime: 'audio/mp4', size_bytes: 184320,
    reference: 'Jarvis, open Safari', annotated_at: iso(-170), created_at: iso(-190),
  },
  {
    id: 'clip-weather', set_id: 'set-smoke', filename: 'weather-tomorrow.wav',
    mime: 'audio/wav', size_bytes: 422912,
    reference: 'Jarvis what is the weather tomorrow', annotated_at: iso(-168), created_at: iso(-188),
  },
  {
    id: 'clip-timer', set_id: 'set-smoke', filename: 'set-a-timer.mp3',
    mime: 'audio/mpeg', size_bytes: 256104,
    reference: null, annotated_at: null, created_at: iso(-187),
  },
  {
    id: 'clip-notes', set_id: 'set-noisy', filename: 'noisy-notes.wav',
    mime: 'audio/wav', size_bytes: 512018,
    reference: 'Jarvis take a note buy coffee', annotated_at: iso(-88), created_at: iso(-98),
  },
  {
    id: 'clip-music', set_id: 'set-noisy', filename: 'cafe-music.m4a',
    mime: 'audio/mp4', size_bytes: 398220,
    reference: null, annotated_at: null, created_at: iso(-97),
  },
];

let sets = [
  { id: 'set-smoke', name: 'Jarvis smoke test', created_at: iso(-200) },
  { id: 'set-noisy', name: 'Noisy room samples', created_at: iso(-100) },
];

const alignmentA = [
  { op: 'eq', ref: 'jarvis', hyp: 'jarvis' },
  { op: 'sub', ref: 'open', hyp: 'opens' },
  { op: 'del', ref: 'safari', hyp: null },
  { op: 'ins', ref: null, hyp: 'please' },
];

const result = (overrides) => ({
  clip_id: 'clip-hello', filename: 'jarvis-open-safari.m4a',
  reference: 'Jarvis, open Safari', hypothesis: 'jarvis opens please', command: 'opens please',
  wake_detected: true, wake_expected: true, ref_words: 3, subs: 1, dels: 1, ins: 1,
  wer: 1, cer: 0.36, alignment: alignmentA, error: null, latency_ms: 1280,
  ...overrides,
});

let runs = [
  {
    id: 'run-baseline', set_id: 'set-smoke', name: 'Baseline · Sep 25', status: 'done',
    jarvis_config: copy(engine.config), clips_total: 2, done_count: 2, error_count: 0,
    wer: 0.5, cer: 0.18, wake_accuracy: 1, error: null,
    created_at: iso(-150), finished_at: iso(-146),
    results: [
      result({ wer: 1, cer: 0.36 }),
      result({
        clip_id: 'clip-weather', filename: 'weather-tomorrow.wav',
        reference: 'Jarvis what is the weather tomorrow',
        hypothesis: 'jarvis what is the weather tomorrow', command: 'what is the weather tomorrow',
        ref_words: 6, subs: 0, dels: 0, ins: 0, wer: 0, cer: 0,
        alignment: ['jarvis', 'what', 'is', 'the', 'weather', 'tomorrow'].map((word) => ({ op: 'eq', ref: word, hyp: word })),
        latency_ms: 1540,
      }),
    ],
  },
  {
    id: 'run-tuned', set_id: 'set-smoke', name: 'Wake words tuned', status: 'done',
    jarvis_config: copy(engine.config), clips_total: 2, done_count: 2, error_count: 0,
    wer: 0.1111, cer: 0.04, wake_accuracy: 1, error: null,
    created_at: iso(-60), finished_at: iso(-56),
    results: [
      result({
        hypothesis: 'jarvis open safari', command: 'open safari', subs: 0, dels: 0, ins: 0,
        wer: 0, cer: 0, alignment: ['jarvis', 'open', 'safari'].map((word) => ({ op: 'eq', ref: word, hyp: word })),
        latency_ms: 1120,
      }),
      result({
        clip_id: 'clip-weather', filename: 'weather-tomorrow.wav',
        reference: 'Jarvis what is the weather tomorrow',
        hypothesis: 'jarvis what is weather tomorrow', command: 'what is weather tomorrow',
        ref_words: 6, subs: 0, dels: 1, ins: 0, wer: 0.1667, cer: 0.08,
        alignment: [
          { op: 'eq', ref: 'jarvis', hyp: 'jarvis' }, { op: 'eq', ref: 'what', hyp: 'what' },
          { op: 'eq', ref: 'is', hyp: 'is' }, { op: 'del', ref: 'the', hyp: null },
          { op: 'eq', ref: 'weather', hyp: 'weather' }, { op: 'eq', ref: 'tomorrow', hyp: 'tomorrow' },
        ],
        latency_ms: 1375,
      }),
    ],
  },
  {
    id: 'run-running', set_id: 'set-noisy', name: 'Noisy room · live', status: 'running',
    jarvis_config: copy(engine.config), clips_total: 4, done_count: 1, error_count: 0,
    wer: null, cer: null, wake_accuracy: null, error: null,
    created_at: iso(-2), finished_at: null,
    results: [result({
      clip_id: 'clip-notes', filename: 'noisy-notes.wav', reference: 'Jarvis take a note buy coffee',
      hypothesis: 'jarvis take note buy coffee', command: 'take note buy coffee',
      ref_words: 6, subs: 0, dels: 1, ins: 0, wer: 0.1667, cer: 0.08,
      alignment: [
        { op: 'eq', ref: 'jarvis', hyp: 'jarvis' }, { op: 'eq', ref: 'take', hyp: 'take' },
        { op: 'del', ref: 'a', hyp: null }, { op: 'eq', ref: 'note', hyp: 'note' },
        { op: 'eq', ref: 'buy', hyp: 'buy' }, { op: 'eq', ref: 'coffee', hyp: 'coffee' },
      ],
    })],
  },
];

const setSummary = (set) => {
  const setClips = clips.filter((clip) => clip.set_id === set.id);
  const lastRun = runs.filter((run) => run.set_id === set.id)
    .sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
  return {
    ...set,
    clips_total: setClips.length,
    annotated_count: setClips.filter((clip) => clip.reference?.trim()).length,
    last_run: lastRun ? stripResults(lastRun) : null,
  };
};

// A tiny valid WAV payload keeps the mock audio endpoint usable by <audio>.
const silentWav = () => {
  const bytes = new Uint8Array(44);
  const view = new DataView(bytes.buffer);
  const write = (at, value) => [...value].forEach((char, i) => view.setUint8(at + i, char.charCodeAt(0)));
  write(0, 'RIFF'); view.setUint32(4, 36, true); write(8, 'WAVEfmt ');
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, 8000, true); view.setUint32(28, 16000, true); view.setUint16(32, 2, true);
  view.setUint16(34, 16, true); write(36, 'data'); view.setUint32(40, 0, true);
  return new Blob([bytes], { type: 'audio/wav' });
};

const stripResults = ({ results: _results, ...run }) => copy(run);
const pause = async (value, ms = 120) => new Promise((resolve) => setTimeout(() => resolve(copy(value)), ms));

export const mockVoiceApi = {
  voiceEngine: () => pause(engine),
  voiceSets: () => pause(sets.map(setSummary)),
  createVoiceSet: async ({ name }) => {
    const set = { id: uid('set'), name, created_at: new Date().toISOString() };
    sets = [set, ...sets];
    return pause(set);
  },
  voiceSet: (id) => {
    const set = sets.find((item) => item.id === id);
    if (!set) return Promise.reject(new Error('Không tìm thấy voice set'));
    return pause({ ...set, clips: clips.filter((clip) => clip.set_id === id) });
  },
  updateVoiceSet: async (id, payload) => {
    sets = sets.map((set) => set.id === id ? { ...set, ...payload } : set);
    return pause(sets.find((set) => set.id === id));
  },
  deleteVoiceSet: async (id) => {
    sets = sets.filter((set) => set.id !== id);
    clips = clips.filter((clip) => clip.set_id !== id);
    runs = runs.filter((run) => run.set_id !== id);
    return pause({ ok: true });
  },
  uploadVoiceClips: async (setId, files) => {
    const accepted = [];
    const rejected = [];
    Array.from(files).forEach((file) => {
      const ext = file.name.toLowerCase().split('.').pop();
      if (!['mp3', 'mp4', 'm4a', 'wav'].includes(ext)) {
        rejected.push({ filename: file.name, reason: 'Định dạng không được hỗ trợ' });
      } else if (file.size > 25 * 1024 * 1024) {
        rejected.push({ filename: file.name, reason: 'File lớn hơn 25 MB' });
      } else {
        accepted.push({
          id: uid('clip'), set_id: setId, filename: file.name, mime: file.type || `audio/${ext}`,
          size_bytes: file.size, reference: null, annotated_at: null, created_at: new Date().toISOString(),
        });
      }
    });
    clips = [...clips, ...accepted];
    return pause({ clips: accepted, rejected });
  },
  updateVoiceClip: async (id, { reference }) => {
    const clean = reference?.trim() || null;
    clips = clips.map((clip) => clip.id === id
      ? { ...clip, reference: clean, annotated_at: clean ? new Date().toISOString() : null }
      : clip);
    return pause(clips.find((clip) => clip.id === id));
  },
  deleteVoiceClip: async (id) => {
    clips = clips.filter((clip) => clip.id !== id);
    return pause({ ok: true });
  },
  voiceClipAudio: () => Promise.resolve(silentWav()),
  createVoiceRun: async (setId, { name } = {}) => {
    const total = clips.filter((clip) => clip.set_id === setId && clip.reference?.trim()).length;
    if (!total) return Promise.reject(new Error('Voice set chưa có clip được gán nhãn'));
    const run = {
      id: uid('run'), set_id: setId, name: name || `Jarvis run · ${new Date().toLocaleString('en-US')}`,
      status: 'queued', jarvis_config: copy(engine.config), clips_total: total, done_count: 0,
      error_count: 0, wer: null, cer: null, wake_accuracy: null, error: null,
      created_at: new Date().toISOString(), finished_at: null, results: [],
    };
    runs = [run, ...runs];
    return pause(stripResults(run));
  },
  voiceRuns: (setId) => pause(runs.filter((run) => !setId || run.set_id === setId)
    .sort((a, b) => b.created_at.localeCompare(a.created_at)).map(stripResults)),
  voiceRun: async (id) => {
    let run = runs.find((item) => item.id === id);
    if (!run) throw new Error('Không tìm thấy run');
    if (run.status === 'queued') run = Object.assign(run, { status: 'running' });
    else if (run.status === 'running' && run.done_count < run.clips_total) {
      run.done_count += 1;
      if (run.done_count >= run.clips_total) {
        Object.assign(run, { status: 'done', wer: 0.1667, cer: 0.08, wake_accuracy: 1, finished_at: new Date().toISOString() });
      }
    }
    return pause(run);
  },
  deleteVoiceRun: async (id) => {
    runs = runs.filter((run) => run.id !== id);
    return pause({ ok: true });
  },
  compareVoiceRuns: async (ids) => {
    const selected = ids.map((id) => runs.find((run) => run.id === id)).filter(Boolean);
    const clipIds = [...new Set(selected.flatMap((run) => run.results.map((item) => item.clip_id)))];
    return pause({
      runs: selected.map(stripResults),
      clips: clipIds.map((clipId) => {
        const clip = clips.find((item) => item.id === clipId);
        return {
          clip_id: clipId, filename: clip?.filename || clipId, reference: clip?.reference || null,
          results: Object.fromEntries(selected.map((run) => [run.id, run.results.find((item) => item.clip_id === clipId) || null])),
        };
      }),
    });
  },
};
