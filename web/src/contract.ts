// Written by `python tests/test_contract.py` from the server's code. Do not edit.

export const AUDIO_SUFFIXES = [".mp3", ".wav", ".flac", ".ogg", ".m4a", ".mp4"] as const;
export const CHECKPOINTS = ["lineup", "rhythm", "parts"] as const;
export const ENGINES = ["muscriptor", "fallback", "muscriptor-medium"] as const;
export const JOB_STATES = ["queued", "running", "waiting", "finished", "failed", "stopped"] as const;
export const MODES = ["quality", "fast"] as const;
export const OPERATIONS = ["reassign", "swap", "copy", "merge", "remove"] as const;
export const PICTURE_SUFFIXES = [".png", ".jpg", ".jpeg"] as const;
export const SHEET_CHECKPOINTS = ["tracks"] as const;
export const SHEET_SUFFIXES = [".pdf", ".png", ".jpg", ".jpeg"] as const;
export const STEMS = ["guitar", "lead_guitar", "rhythm_guitar", "bass", "drums", "lead_vocals", "backing_vocals", "other", "piano"] as const;
export const TECHNIQUES = ["bend", "slide", "hammer", "pull", "vibrato", "palm_mute"] as const;
export const VOICINGS = ["jazz", "standard"] as const;
export const ADMIN = "admin";
export const LONG_PASSWORD = 12;
export const INVITATION_HOURS = 48;
export const CLOSE_PERCENT = 15;
