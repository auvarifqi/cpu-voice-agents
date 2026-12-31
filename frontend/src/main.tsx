import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  ArrowUp,
  ArrowUpRight,
  ChevronDown,
  CircleStop,
  Copy,
  Download,
  Headphones,
  Languages,
  Lightbulb,
  MessageSquareText,
  Mic,
  MicOff,
  MoreHorizontal,
  Phone,
  PhoneOff,
  Settings2,
  Sparkles,
  Trash2,
  Volume2,
  VolumeX,
  X,
  Check,
  Activity,
  BookOpen,
  Compass,
} from "lucide-react";
import "@fontsource-variable/inter/index.css";
import Orb from "./Orb";
import { AudioSession } from "./audio";
import "./style.css";

type Turn = { role: "user" | "agent"; text: string; time: string };
type Locale = "en" | "id";
const languages = { en: "English", id: "Bahasa Indonesia" } as const;
const examples = {
  en: "Hello, I’m Vela. This is how I sound on your device.",
  id: "Halo, aku Vela. Mau ngobrol tentang apa hari ini?",
};
type Info = {
  language: Locale;
  languages: Locale[];
  tts_only?: boolean;
  profile: string;
  ready: boolean;
  error?: string;
  profiles: string[];
  installed: string[];
  voices: string[];
  tts: boolean;
};
type Config = {
  agent: string;
  voice: string;
  speed: number;
  silence: number;
  device: string;
};
const agents = [
  {
    id: "assistant",
    name: "Personal assistant",
    voice: "af_heart",
    greeting: "Hi, I’m Vela. What would you like to talk about?",
    ideas: [
      "Help me plan my day",
      "Teach me something new",
      "Brainstorm ideas with me",
    ],
  },
  {
    id: "coach",
    name: "English coach",
    voice: "bf_emma",
    greeting: "Hi, I’m Vela. Let’s practice your English together.",
    ideas: [
      "Practice a job interview",
      "Help me speak more naturally",
      "Start a conversation about travel",
    ],
  },
  {
    id: "assistant",
    name: "Asisten pribadi",
    voice: "F1",
    greeting: "Halo, aku Vela. Mau ngobrol tentang apa hari ini?",
    ideas: [
      "Bantu aku atur jadwal hari ini",
      "Ajari aku hal baru",
      "Kasih ide buat makan malam",
    ],
  },
];
const initial = {
  agent: "assistant",
  voice: "af_heart",
  speed: 1,
  silence: 600,
  device: "",
};
const clock = () =>
  new Date().toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  });
const welcome = (idx: number): Turn => ({
  role: "agent",
  text: agents[idx].greeting,
  time: clock(),
});
const label = (v: string) =>
  v === "F1"
    ? "Female"
    : v === "M1"
      ? "Male"
      : v.replace(/^[ab][fm]_/, "").replace(/^./, (x) => x.toUpperCase());
const accent = (v: string) =>
  v === "F1" || v === "M1"
    ? "Bahasa Indonesia"
    : v.startsWith("b")
      ? "British English"
      : "American English";
const duration = (n: number) =>
  [Math.floor(n / 60), n % 60].map((x) => String(x).padStart(2, "0")).join(":");
function Logo() {
  return (
    <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
      {[10, 21, 29, 18, 9].map((h, i) => (
        <rect
          key={i}
          fill="currentColor"
          x={2 + i * 6.1}
          y={(32 - h) / 2}
          rx="2"
          width="4"
          height={h}
        />
      ))}
    </svg>
  );
}
async function request(path: string, body?: object) {
  const r = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok) {
    let detail;
    try {
      detail = (await r.json()).detail;
    } catch {}
    throw Error(
      typeof detail === "string"
        ? detail
        : "Request failed. Check your local models.",
    );
  }
  return r;
}
function App() {
  const [config, setConfig] = useState<Config>(initial);
  const [info, setInfo] = useState<Info>({
    language: "en",
    languages: ["en"],
    profile: "balanced",
    ready: false,
    voices: ["af_heart", "bf_emma"],
    profiles: [],
    installed: [],
    tts: false,
  });
  const [view, setView] = useState<"conversation" | "tts">(
    location.hash === "#tts" ? "tts" : "conversation",
  );
  const [panel, setPanel] = useState(""),
    [menu, setMenu] = useState(""),
    [error, setError] = useState("");
  const [messages, setMessages] = useState<Turn[]>(() => [welcome(0)]);
  const [input, setInput] = useState(""),
    [partial, setPartial] = useState("");
  const [call, setCall] = useState(false),
    [mute, setMute] = useState(false),
    [quiet, setQuiet] = useState(false);
  const [status, setStatus] = useState(""),
    [seconds, setSeconds] = useState(0),
    [busy, setBusy] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]),
    [metrics, setMetrics] = useState<Record<string, number>>({});
  const [scripts, setScripts] = useState(examples);
  const [wav, setWav] = useState("");
  const locale = info.language ?? "en";
  const script = scripts[locale];
  const idx = locale === "id" ? 2 : config.agent === "assistant" ? 0 : 1,
    agent = agents[idx];
  const previousTtsOnly = useRef(false);
  const previousLocale = useRef<Locale>("en");
  const level = useRef(0),
    socket = useRef<WebSocket | null>(null),
    audio = useRef<AudioSession | null>(null),
    silent = useRef(false),
    done = useRef(true),
    log = useRef<HTMLDivElement>(null);
  const state = status || (call ? (mute ? "Muted" : "Listening") : "Ready");
  const dialog = useRef<HTMLDialogElement>(null);
  async function refresh() {
    try {
      const data: Info = await (await request("health")).json();
      const next = data.language ?? "en";
      if (next !== previousLocale.current) {
        previousLocale.current = next;
        clear(next === "id" ? 2 : 0);
        setConfig((c) => ({ ...c, agent: "assistant", voice: data.voices[0] }));
        setWav("");
      }
      setInfo(data);
      if (data.tts_only && !previousTtsOnly.current) setView("tts");
      previousTtsOnly.current = !!data.tts_only;
      setConfig((c) =>
        data.voices.includes(c.voice) ? c : { ...c, voice: data.voices[0] },
      );
    } catch {
      setError("Local service unavailable. Start it with make run.");
    }
  }
  useEffect(() => {
    void refresh();
    return () => {
      socket.current?.close();
      audio.current?.close();
    };
  }, []);
  useEffect(() => {
    if (info.ready || info.tts_only) return;
    const id = setInterval(refresh, 10000);
    return () => clearInterval(id);
  }, [info.ready, info.tts_only]);
  useEffect(() => {
    if (!call) return;
    let n = 0;
    const id = setInterval(() => setSeconds(++n), 1000);
    return () => clearInterval(id);
  }, [call]);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [messages, partial]);
  useEffect(() => {
    if (!panel) {
      dialog.current?.close();
      return;
    }
    dialog.current?.showModal();
    if (!call && !busy) void refresh();
    navigator.mediaDevices
      ?.enumerateDevices()
      .then((list) => setDevices(list.filter((x) => x.kind === "audioinput")))
      .catch(() => {});
    const update = () =>
      request("metrics")
        .then((r) => r.json())
        .then(setMetrics)
        .catch(() => {});
    void update();
    const id = setInterval(update, 2500);
    return () => clearInterval(id);
  }, [panel]);
  useEffect(
    () => () => {
      if (wav) URL.revokeObjectURL(wav);
    },
    [wav],
  );
  function send(event: object) {
    if (socket.current?.readyState === 1)
      socket.current.send(JSON.stringify(event));
  }
  function change(values: Partial<Config>) {
    const next = { ...config, ...values };
    setConfig(next);
    send({ type: "config", ...next });
    setWav("");
  }
  function stop() {
    silent.current = false;
    setQuiet(false);
    discarding.current = false;
    const ws = socket.current;
    socket.current = null;
    ws?.close();
    audio.current?.close();
    audio.current = null;
    done.current = true;
    setCall(false);
    setStatus("");
    setSeconds(0);
    setPartial("");
    setMute(false);
  }
  const discarding = useRef(false);
  function interrupt() {
    discarding.current = true;
    send({ type: "interrupt" });
    audio.current?.flush();
    done.current = true;
    setStatus("");
  }
  function clear(i = idx) {
    stop();
    setMenu("");
    setInput("");
    setMessages([welcome(i)]);
    setError("");
  }
  function handle(event: MessageEvent) {
    if (event.data instanceof ArrayBuffer) {
      if (!silent.current && !discarding.current) {
        setStatus("Speaking");
        audio.current?.play(event.data);
      }
      return;
    }
    const m = JSON.parse(event.data);
    if (m.type === "interrupt" || m.type === "user") discarding.current = false;
    if (discarding.current && m.type !== "error") return;
    if (m.type === "partial") setPartial(m.text);
    if (m.type === "interrupt") {
      audio.current?.flush();
      setStatus("");
      done.current = true;
    }
    if (m.type === "user") {
      audio.current?.flush();
      done.current = false;
      setStatus("Thinking");
      setPartial("");
      setMessages((old) => [
        ...old,
        { role: "user", text: m.text, time: clock() },
      ]);
    }
    if (m.type === "delta") {
      setMessages((old) => {
        const last = old[old.length - 1];
        return last.role === "user"
          ? [...old, { role: "agent", text: m.text, time: clock() }]
          : [...old.slice(0, -1), { ...last, text: last.text + m.text }];
      });
    }
    if (m.type === "done") {
      done.current = true;
      if (!audio.current?.queue.size) setStatus("");
    }
    if (m.type === "error") {
      setError(m.text);
      stop();
    }
  }
  async function start(text?: string) {
    if (busy) return;
    if (!info.ready) {
      setError(info.error || "Local models are loading. Try again shortly.");
      void refresh();
      return;
    }
    setError("");
    try {
      if (!audio.current)
        audio.current = new AudioSession(level, () => {
          if (done.current) setStatus("");
        });
      const session = audio.current;
      await session.ctx.resume();
      if (!socket.current) {
        setStatus("Connecting");
        const ws = (socket.current = new WebSocket(
          (location.protocol === "https:" ? "wss://" : "ws://") +
            location.host +
            "/ws/conversation",
        ));
        ws.binaryType = "arraybuffer";
        ws.onmessage = (e) => {
          if (ws === socket.current) handle(e);
        };
        ws.onclose = () => {
          if (ws === socket.current) {
            stop();
            setError("Connection closed. Start again to reconnect.");
          }
        };
        await new Promise<void>((resolve, reject) => {
          ws.onopen = () => resolve();
          ws.onerror = () =>
            reject(Error("Cannot connect to the voice server."));
        });
        if (ws !== socket.current) return;
        send({ type: "config", ...config });
        setStatus("");
      }
      if (text) {
        if (status) interrupt();
        send({ type: "text", text });
        setInput("");
      } else {
        setStatus("Connecting");
        await session.capture(config.device, (x) => {
          if (socket.current?.readyState === 1) socket.current.send(x);
        });
        if (session !== audio.current) return;
        setStatus("");
        setCall(true);
      }
    } catch (e) {
      stop();
      setError(
        text
          ? String(e)
          : "Microphone unavailable. Allow access in the browser or type a message.",
      );
    }
  }
  async function synth() {
    setBusy(true);
    setError("");
    setWav("");
    try {
      const r = await request("tts", {
        text: script,
        voice: config.voice,
        speed: config.speed,
      });
      setWav(URL.createObjectURL(await r.blob()));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  async function profile(name: string, language: Locale = locale) {
    stop();
    setSwitching(true);
    setBusy(true);
    setError("");
    try {
      await request("profile", { name, language });
      setWav("");
      clear();
      await refresh();
    } catch (e) {
      setError(String(e));
      await refresh();
    } finally {
      setBusy(false);
      setSwitching(false);
      setPanel("");
    }
  }
  const languageField = (
    <label>
      {switching ? "Loading models…" : "Language"}
      <select
        aria-label="Language"
        value={locale}
        disabled={busy || call || !!status}
        onChange={(e) => {
          const next = e.target.value as Locale;
          void profile(
            next === "id" && info.profile === "reference"
              ? "balanced"
              : info.profile,
            next,
          );
        }}
      >
        {(Object.keys(languages) as Locale[]).map((code) => {
          const available = code === locale || info.languages?.includes(code);
          return (
            <option key={code} value={code} disabled={!available}>
              {languages[code]}
              {available ? "" : " · download required"}
            </option>
          );
        })}
      </select>
    </label>
  );
  const voiceFields = (
    <>
      <label>
        Voice
        <select
          disabled={busy}
          value={config.voice}
          onChange={(e) => change({ voice: e.target.value })}
        >
          {info.voices.map((v) => (
            <option value={v} key={v}>
              {label(v)} · {accent(v)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Speaking speed <span>{config.speed.toFixed(1)}×</span>
        <input
          type="range"
          min=".7"
          max="1.3"
          step=".1"
          value={config.speed}
          onChange={(e) => change({ speed: +e.target.value })}
        />
      </label>
    </>
  );
  const icons = [Compass, BookOpen, Lightbulb];
  return (
    <div
      className="app"
      onClick={() => setMenu("")}
      onKeyDown={(e) => {
        if (e.key === "Escape") setMenu("");
      }}
    >
      <header>
        <div className="brand">
          <Logo />
          Vela
        </div>
        <nav>
          {(["conversation", "tts"] as const).map((v, i) => (
            <button
              disabled={switching || (v === "conversation" && info.tts_only)}
              className={view === v ? "selected" : ""}
              key={v}
              onClick={() => {
                if (v !== view) {
                  stop();
                  setView(v);
                  history.replaceState(
                    null,
                    "",
                    v === "tts" ? "#tts" : location.pathname,
                  );
                  setError("");
                }
              }}
            >
              {i ? <AudioLines /> : <MessageSquareText />}
              {i ? "Text to speech" : "Conversation"}
            </button>
          ))}
        </nav>
        <div className="tools">
          <button className="online" onClick={() => setPanel("settings")}>
            <i className={info.ready ? "green" : ""} />
            {info.ready
              ? "Local CPU"
              : info.tts
                ? "Voice only"
                : "Setup required"}
          </button>
          <button
            className="icon"
            aria-label="Settings"
            onClick={() => setPanel("settings")}
          >
            <Settings2 />
          </button>
        </div>
      </header>
      {error && (
        <div role="alert">
          {error}
          <button aria-label="Dismiss" onClick={() => setError("")}>
            <X />
          </button>
        </div>
      )}
      <main>
        <section className="stage">
          <div className="visual">
            <Orb level={level} state={state} />
          </div>
          {view === "conversation" ? (
            <>
              {locale === "id" ? (
                <button className="agent" onClick={() => setPanel("settings")}>
                  {agent.name}
                  <ChevronDown />
                </button>
              ) : (
                <div className="relative">
                  <button
                    className="agent"
                    aria-expanded={menu === "agent"}
                    onClick={(e) => {
                      e.stopPropagation();
                      setMenu(menu === "agent" ? "" : "agent");
                    }}
                  >
                    {agent.name}
                    <ChevronDown />
                  </button>
                  {menu === "agent" && (
                    <div className="menu agents">
                      {agents.slice(0, 2).map((a, i) => (
                        <button
                          key={a.id}
                          onClick={() => {
                            if (idx !== i) {
                              clear(i);
                              change({
                                agent: a.id,
                                voice: info.voices.includes(a.voice)
                                  ? a.voice
                                  : info.voices[i] || info.voices[0],
                              });
                            }
                          }}
                        >
                          {i ? <Languages /> : <Sparkles />}
                          {a.name}
                          {idx === i && <Check />}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
              <div className="sub" aria-live="polite">
                {state === "Ready" ? (
                  <button onClick={() => setPanel("settings")}>
                    <AudioLines />
                    {label(config.voice)}
                    <b>·</b>
                    {accent(config.voice)}
                  </button>
                ) : (
                  <>
                    {state}
                    {call ? " · " + duration(seconds) : ""}
                  </>
                )}
              </div>
              <div className="controls">
                {call && (
                  <button
                    className="circle"
                    aria-label={mute ? "Unmute microphone" : "Mute microphone"}
                    onClick={() => {
                      audio.current?.mute(!mute);
                      send({ type: "reset_audio" });
                      setPartial("");
                      setMute(!mute);
                    }}
                  >
                    {mute ? <MicOff /> : <Mic />}
                  </button>
                )}
                {call ? (
                  <button className="primary end" onClick={stop}>
                    <PhoneOff />
                    End call
                  </button>
                ) : status && status !== "Connecting" ? (
                  <button className="primary" onClick={interrupt}>
                    <CircleStop />
                    Stop reply
                  </button>
                ) : (
                  <button
                    className="primary"
                    disabled={status === "Connecting" || busy}
                    onClick={() => start()}
                  >
                    <Phone />
                    {status === "Connecting" ? "Connecting…" : "Start call"}
                  </button>
                )}
                {call && (
                  <button
                    className="circle"
                    aria-label={quiet ? "Enable speaker" : "Mute speaker"}
                    onClick={() => {
                      silent.current = !quiet;
                      setQuiet(!quiet);
                      if (!quiet) {
                        audio.current?.flush();
                        if (done.current) setStatus("");
                      }
                    }}
                  >
                    {quiet ? <VolumeX /> : <Volume2 />}
                  </button>
                )}
              </div>
            </>
          ) : (
            <>
              <h1>Text to speech</h1>
              <div className="sub">Create audio on your device</div>
            </>
          )}
        </section>
        {view === "conversation" ? (
          <section className="card">
            <div className="cardhead">
              <h2>Transcript</h2>
              <div className="flex gap-1">
                {call && status && (
                  <button
                    aria-label="Stop reply"
                    className="icon"
                    onClick={interrupt}
                  >
                    <CircleStop />
                  </button>
                )}
                <button
                  className="icon"
                  aria-label="Transcript options"
                  onClick={(e) => {
                    e.stopPropagation();
                    setMenu(menu === "log" ? "" : "log");
                  }}
                >
                  <MoreHorizontal />
                </button>
              </div>
              {menu === "log" && (
                <div className="menu more">
                  <button
                    onClick={() =>
                      navigator.clipboard
                        .writeText(
                          messages
                            .map(
                              (m) =>
                                (m.role === "user" ? "You" : "Vela") +
                                " — " +
                                m.text,
                            )
                            .join("\n"),
                        )
                        .catch(() => setError("Clipboard unavailable."))
                    }
                  >
                    <Copy />
                    Copy transcript
                  </button>
                  <button onClick={() => clear()}>
                    <Trash2 />
                    Clear conversation
                  </button>
                </div>
              )}
            </div>
            <div className="scroll" ref={log} role="log">
              {messages.map((m, i) => (
                <article key={i}>
                  <div className={"avatar " + m.role}>
                    {m.role === "user" ? "Y" : <Logo />}
                  </div>
                  <div>
                    <strong>{m.role === "user" ? "You" : "Vela"}</strong>
                    <time>{m.time}</time>
                    <p lang={locale}>{m.text}</p>
                  </div>
                </article>
              ))}
              {partial && <p className="partial">{partial}</p>}
              {messages.length === 1 && !call && (
                <div className="ideas">
                  <div>Try a prompt</div>
                  {agent.ideas.map((idea, i) => {
                    const Icon = icons[i];
                    return (
                      <button
                        disabled={busy || !!status}
                        key={idea}
                        onClick={() => start(idea)}
                      >
                        <Icon />
                        {idea}
                        <ArrowUpRight />
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (input.trim()) void start(input.trim());
              }}
            >
              <input
                aria-label="Message"
                maxLength={650}
                value={input}
                placeholder={
                  locale === "id" ? "Ketik pesan…" : "Type a message…"
                }
                onChange={(e) => setInput(e.target.value)}
              />
              <button
                className="send"
                aria-label="Send message"
                disabled={!input.trim() || busy || status === "Connecting"}
              >
                <ArrowUp />
              </button>
            </form>
          </section>
        ) : (
          <section className="card playground">
            <h2>Voice playground</h2>
            <textarea
              aria-label="Text to speak"
              maxLength={1500}
              value={script}
              onChange={(e) => {
                setScripts({ ...scripts, [locale]: e.target.value });
                setWav("");
              }}
            />
            <div className="speech-selectors">
              {languageField}
              {voiceFields}
            </div>
            <button
              className="primary"
              disabled={busy || !script.trim()}
              onClick={synth}
            >
              <Headphones />
              {switching
                ? "Loading models…"
                : busy
                  ? "Generating…"
                  : "Generate speech"}
            </button>
            {wav && (
              <div className="flex items-center gap-3">
                <audio controls src={wav} autoPlay />
                <a aria-label="Download WAV" download="vela.wav" href={wav}>
                  <Download />
                </a>
              </div>
            )}
          </section>
        )}
      </main>
      <dialog
        ref={dialog}
        onCancel={() => setPanel("")}
        onClick={(e) => {
          if (e.target === dialog.current) setPanel("");
        }}
      >
        <div className="inner">
          <div className="flex items-center justify-between">
            <h2>Settings</h2>
            <button
              className="icon"
              aria-label="Close settings"
              onClick={() => setPanel("")}
            >
              <X />
            </button>
          </div>
          {info.error && <p>{info.error}</p>}
          {languageField}
          <small>
            Switching languages clears the conversation.{" "}
            {locale === "id" && "Transcripts appear after a pause. "}
            {info.languages?.length === 1 && (
              <>
                Install {locale === "id" ? "English" : "Bahasa Indonesia"} with{" "}
                <code>
                  make {info.tts_only ? "download-tts" : "download-models"}{" "}
                  LANGUAGE=
                  {locale === "id" ? "en" : "id"}
                  {!info.tts_only &&
                    !["reference", "balanced"].includes(info.profile) &&
                    " PROFILE=" + info.profile}
                </code>
                .
              </>
            )}
          </small>
          {!info.tts_only && (
            <>
              <label>
                Model profile
                <select
                  value={info.profile}
                  disabled={busy || call || !!status}
                  onChange={(e) => profile(e.target.value)}
                >
                  {info.profiles.map((p) => (
                    <option
                      value={p}
                      key={p}
                      disabled={!info.installed.includes(p)}
                    >
                      {p}
                      {info.installed.includes(p) ? "" : " · download required"}
                    </option>
                  ))}
                </select>
              </label>
              <small>
                Install a profile with{" "}
                <code>
                  make download-models PROFILE=fast
                  {locale === "id" ? " LANGUAGE=id" : ""}
                </code>
                . Switching profiles starts a fresh conversation.
              </small>
            </>
          )}
          {voiceFields}
          <label>
            Microphone
            <select
              disabled={call}
              value={config.device}
              onChange={(e) => change({ device: e.target.value })}
            >
              <option value="">System default</option>
              {devices
                .filter((d) => d.deviceId)
                .map((d, i) => (
                  <option key={d.deviceId} value={d.deviceId}>
                    {d.label || "Microphone " + (i + 1)}
                  </option>
                ))}
            </select>
          </label>
          <label>
            End of speech <span>{config.silence} ms</span>
            <input
              type="range"
              min="300"
              max="1500"
              step="100"
              value={config.silence}
              onChange={(e) => change({ silence: +e.target.value })}
            />
          </label>
          <h3>
            <Activity />
            Performance
          </h3>
          {Object.entries(metrics).map(([k, v]) => (
            <div className="metric" key={k}>
              {k}
              <span>{v}</span>
            </div>
          ))}
          <button
            className="primary"
            onClick={() => {
              void refresh();
              setPanel("");
            }}
          >
            Done
          </button>
        </div>
      </dialog>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
