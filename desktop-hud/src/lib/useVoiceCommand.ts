import { useCallback, useEffect, useRef, useState } from 'react';

export type VoiceLang = 'id-ID' | 'en-US';
export type VoiceEngineMode = 'web_speech' | 'audio_fallback' | 'text_fallback';

interface SpeechRecognitionAlternativeLike {
  transcript: string;
  confidence: number;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechRecognitionAlternativeLike;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: SpeechRecognitionResultLike;
  };
}

interface SpeechRecognitionErrorEventLike {
  error: string;
  message?: string;
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onstart: (() => void) | null;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

interface UseVoiceCommandOptions {
  lang?: VoiceLang;
  onInterim?: (text: string) => void;
  onFinal: (text: string) => void;
}

export interface VoiceCommandState {
  supported: boolean;
  listening: boolean;
  mode: VoiceEngineMode;
  lang: VoiceLang;
  setLang: (lang: VoiceLang) => void;
  interimText: string;
  audioLevel: number;
  statusHint: string | null;
  start: () => void;
  stop: () => void;
  toggle: () => void;
  clearHint: () => void;
}

/**
 * Dual-path voice dictation hook:
 *   1. Primary: Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`)
 *   2. Fallback: Web Audio `getUserMedia` live RMS monitor + text dictation prompt
 *      (essential inside offline Electron builds where Chromium's speech service is unreachable)
 */
export function useVoiceCommand(options: UseVoiceCommandOptions): VoiceCommandState {
  const [lang, setLang] = useState<VoiceLang>(options.lang ?? 'id-ID');
  const [listening, setListening] = useState(false);
  const [mode, setMode] = useState<VoiceEngineMode>(() =>
    getSpeechRecognitionCtor() ? 'web_speech' : 'audio_fallback'
  );
  const [interimText, setInterimText] = useState('');
  const [audioLevel, setAudioLevel] = useState(0);
  const [statusHint, setStatusHint] = useState<string | null>(null);

  const onFinalRef = useRef(options.onFinal);
  const onInterimRef = useRef(options.onInterim);
  onFinalRef.current = options.onFinal;
  onInterimRef.current = options.onInterim;

  const recogRef = useRef<SpeechRecognitionLike | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const meterRafRef = useRef<number | null>(null);
  const listeningRef = useRef(false);

  const stopAudioMeter = useCallback(() => {
    if (meterRafRef.current !== null) {
      window.cancelAnimationFrame(meterRafRef.current);
      meterRafRef.current = null;
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    setAudioLevel(0);
  }, []);

  const stop = useCallback(() => {
    listeningRef.current = false;
    setListening(false);
    setInterimText('');
    if (recogRef.current) {
      try {
        recogRef.current.onend = null;
        recogRef.current.stop();
      } catch {
        // Ignore stop error if recognition already closed
      }
      recogRef.current = null;
    }
    stopAudioMeter();
  }, [stopAudioMeter]);

  const startAudioFallback = useCallback(
    async (reason: string) => {
      stopAudioMeter();
      if (!navigator.mediaDevices?.getUserMedia) {
        setMode('text_fallback');
        setListening(false);
        listeningRef.current = false;
        setStatusHint(`${reason} Ketik perintah langsung lalu tekan Enter.`);
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        streamRef.current = stream;
        const ctx = new AudioContext();
        audioCtxRef.current = ctx;
        const src = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        src.connect(analyser);
        const data = new Uint8Array(analyser.frequencyBinCount);

        setMode('audio_fallback');
        setListening(true);
        listeningRef.current = true;
        setStatusHint(
          `${reason} Mic aktif — ketik atau gunakan Win+H untuk dikte offline.`
        );

        const tick = () => {
          if (!listeningRef.current) return;
          analyser.getByteTimeDomainData(data);
          let sumSq = 0;
          for (let i = 0; i < data.length; i++) {
            const norm = (data[i] - 128) / 128;
            sumSq += norm * norm;
          }
          const rms = Math.sqrt(sumSq / data.length);
          setAudioLevel(Math.min(1, rms * 4.5));
          meterRafRef.current = window.requestAnimationFrame(tick);
        };
        meterRafRef.current = window.requestAnimationFrame(tick);
      } catch {
        setMode('text_fallback');
        setListening(false);
        listeningRef.current = false;
        setStatusHint('Izin mikrofon ditolak / tidak terdeteksi. Ketik perintah lalu Enter.');
      }
    },
    [stopAudioMeter]
  );

  const start = useCallback(() => {
    stop();
    setStatusHint(null);
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      void startAudioFallback('Web Speech API tidak tersedia.');
      return;
    }

    try {
      const recog = new Ctor();
      recog.lang = lang;
      recog.continuous = false;
      recog.interimResults = true;
      recog.maxAlternatives = 1;
      recogRef.current = recog;
      setMode('web_speech');

      recog.onstart = () => {
        listeningRef.current = true;
        setListening(true);
        setAudioLevel(0.45);
        setStatusHint(`Mendengarkan (${lang === 'id-ID' ? 'Bahasa ID' : 'English'})…`);
      };

      recog.onresult = (event) => {
        let interim = '';
        let finalStr = '';
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const item = event.results[i];
          const text = item?.[0]?.transcript ?? '';
          if (item?.isFinal) {
            finalStr += text;
          } else {
            interim += text;
          }
        }
        if (interim.trim()) {
          setInterimText(interim.trim());
          setAudioLevel(0.75);
          onInterimRef.current?.(interim.trim());
        }
        if (finalStr.trim()) {
          const cleaned = finalStr.trim();
          setInterimText('');
          setStatusHint(null);
          onFinalRef.current(cleaned);
        }
      };

      recog.onerror = (ev) => {
        recogRef.current = null;
        if (ev.error === 'network' || ev.error === 'service-not-allowed') {
          void startAudioFallback('Speech service offline.');
        } else if (ev.error === 'not-allowed' || ev.error === 'audio-capture') {
          listeningRef.current = false;
          setListening(false);
          setMode('text_fallback');
          setStatusHint('Mikrofon diblokir atau tidak tersedia. Gunakan input teks / Win+H.');
        } else if (ev.error === 'no-speech') {
          listeningRef.current = false;
          setListening(false);
          setStatusHint('Tidak ada suara terdeteksi. Tekan Alt+V untuk coba lagi.');
        } else {
          listeningRef.current = false;
          setListening(false);
          setStatusHint(`Dikte berhenti (${ev.error}).`);
        }
      };

      recog.onend = () => {
        recogRef.current = null;
        if (listeningRef.current) {
          listeningRef.current = false;
          setListening(false);
          setAudioLevel(0);
        }
      };

      recog.start();
    } catch {
      void startAudioFallback('Gagal memulai Web Speech API.');
    }
  }, [lang, startAudioFallback, stop]);

  const toggle = useCallback(() => {
    if (listeningRef.current) {
      stop();
    } else {
      start();
    }
  }, [start, stop]);

  useEffect(() => stop, [stop]);

  return {
    supported: Boolean(getSpeechRecognitionCtor()),
    listening,
    mode,
    lang,
    setLang,
    interimText,
    audioLevel,
    statusHint,
    start,
    stop,
    toggle,
    clearHint: () => setStatusHint(null),
  };
}
