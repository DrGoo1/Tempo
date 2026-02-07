import React, { useEffect, useState } from "react";
import FileDrop from "../components/FileDrop";
import MvsepPanel from "../components/MvsepPanel";
import ConvertPanel from "../components/ConvertPanel";
import StemList from "../components/StemList";
import { useSessionStore } from "../store";
import { getJson, postForm } from "../api";

const TOKEN_STORAGE_KEY = "trackscribe_mvsep_api_token";

type BootstrapSettings = {
  mvsep_api_token?: string | null;
};

export default function SessionPage() {
  const [apiToken, setApiToken] = useState("");
  const [stereo, setStereo] = useState<File | null>(null);
  const [tempoMidi, setTempoMidi] = useState<File | null>(null);
  const [outputs, setOutputs] = useState<string[]>([]);
  const [midiPath, setMidiPath] = useState<string | null>(null);
  const [log, setLog] = useState<any>(null);
  const [tokenBusy, setTokenBusy] = useState(false);
  const [tokenSaveMsg, setTokenSaveMsg] = useState<string | null>(null);
  const [tokenSaveErr, setTokenSaveErr] = useState<string | null>(null);
  const targetMapId = useSessionStore((s) => s.drumTargetMapId);
  const tempoMode = useSessionStore((s) => s.tempoMode);
  const setTempoMode = useSessionStore((s) => s.setTempoMode);
  const tempoAutoStrategy = useSessionStore((s) => s.tempoAutoStrategy);
  const setTempoAutoStrategy = useSessionStore((s) => s.setTempoAutoStrategy);
  const tempoAutoEscalate = useSessionStore((s) => s.tempoAutoEscalate);
  const setTempoAutoEscalate = useSessionStore((s) => s.setTempoAutoEscalate);
  const midiType = useSessionStore((s) => s.midiType);
  const setMidiType = useSessionStore((s) => s.setMidiType);
  const tempoOptional = tempoMode !== "uploaded" && tempoMode !== "manual";

  useEffect(() => {
    try {
      const cached = window.localStorage.getItem(TOKEN_STORAGE_KEY);
      if (cached) {
        setApiToken(cached);
      }
    } catch (err) {
      console.warn("local token load failed", err);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const boot = await getJson<BootstrapSettings>("/settings/bootstrap");
        if (alive && boot.mvsep_api_token) {
          setApiToken(boot.mvsep_api_token || "");
          try {
            window.localStorage.setItem(TOKEN_STORAGE_KEY, boot.mvsep_api_token || "");
          } catch (err) {
            console.warn("local token save failed", err);
          }
        }
      } catch (err) {
        console.warn("bootstrap load failed", err);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  async function persistToken() {
    setTokenSaveErr(null);
    setTokenSaveMsg(null);
    const trimmed = apiToken.trim();
    if (!trimmed) {
      setTokenSaveErr("Enter a token first.");
      return;
    }
    const form = new FormData();
    form.append("api_token", trimmed);
    setTokenBusy(true);
    try {
      await postForm("/settings/token", form);
      setTokenSaveMsg("Token saved locally.");
      try {
        window.localStorage.setItem(TOKEN_STORAGE_KEY, trimmed);
      } catch (err) {
        console.warn("local token persistence failed", err);
      }
    } catch (err: any) {
      setTokenSaveErr(err.message || String(err));
    } finally {
      setTokenBusy(false);
    }
  }

  useEffect(() => {
    setTokenSaveMsg(null);
    setTokenSaveErr(null);
    if (!apiToken.trim()) {
      try {
        window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      } catch (err) {
        console.warn("local token remove failed", err);
      }
    }
  }, [apiToken]);

  return (
    <div>
      <h2>Umbo Gumbo Track Scribe</h2>

      <div className="card">
        <div className="row">
          <label>MVSEP API Token</label>
          <input
            value={apiToken}
            onChange={(e) => setApiToken(e.target.value)}
            placeholder="paste token"
            style={{ width: 360 }}
          />
          <button onClick={persistToken} disabled={tokenBusy || !apiToken.trim()}>
            {tokenBusy ? "Saving..." : "Save Token"}
          </button>
        </div>
        <small>Token is used to run MVSEP jobs (Ensemble → DrumSep).</small>
        {tokenSaveMsg && <small style={{ color: "#3ee389" }}>{tokenSaveMsg}</small>}
        {tokenSaveErr && <small style={{ color: "crimson" }}>{tokenSaveErr}</small>}
      </div>

      <div className="card">
        <h3>Inputs</h3>
        <div className="row">
          <FileDrop label="Stereo Mix" accept=".wav,.aif,.aiff,.flac,.mp3" onFile={setStereo} />
          <FileDrop
            label={`Tempo MIDI ${tempoOptional ? "(optional)" : "(required)"}`}
            accept=".mid,.midi"
            onFile={setTempoMidi}
          />
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <label>Tempo Mode</label>
          <select value={tempoMode} onChange={(e) => setTempoMode(e.target.value as any)}>
            <option value="auto">Auto</option>
            <option value="fast">Fast only</option>
            <option value="best">Best pack</option>
            <option value="uploaded">Uploaded tempo MIDI</option>
            <option value="hybrid">Hybrid</option>
            <option value="manual">Manual</option>
          </select>
          <label>Auto Strategy</label>
          <select
            value={tempoAutoStrategy}
            onChange={(e) => setTempoAutoStrategy(e.target.value as any)}
            disabled={tempoMode !== "auto"}
          >
            <option value="fast_first">Fast-first</option>
            <option value="best_first">Best-first</option>
          </select>
          <label>Auto Escalate</label>
          <input
            type="checkbox"
            checked={tempoAutoEscalate}
            disabled={tempoMode !== "auto"}
            onChange={(e) => setTempoAutoEscalate(e.target.checked)}
          />
          <label>MIDI Type</label>
          <select value={String(midiType)} onChange={(e) => setMidiType(Number(e.target.value) as 0 | 1)}>
            <option value="1">Type 1 (multi track)</option>
            <option value="0">Type 0 (single track)</option>
          </select>
        </div>
        <small>
          {tempoOptional
            ? "Tempo MIDI optional: the app will generate a conductor map from DrumSep stems."
            : "Tempo MIDI required when using Uploaded/Manual modes."}
        </small>
        <small style={{ display: "block", marginTop: 8 }}>Target drum map: {targetMapId}</small>
      </div>

      <MvsepPanel apiToken={apiToken} />

      <ConvertPanel
        apiToken={apiToken}
        stereo={stereo}
        tempoMidi={tempoMidi}
        onResult={(res) => {
          setLog(res);
          setOutputs(res.drumsep_outputs || []);
          setMidiPath(res.midi_path || null);
        }}
      />

      <StemList outputs={outputs} midiPath={midiPath} />

      {log?.tempo_midi_path && (
        <div className="card">
          <h3>Tempo Result</h3>
          <small>Engine: {log.tempo_engine_used || "uploaded"}</small>
          {log.tempo_midi_path && (
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 12, marginTop: 6 }}>
              {log.tempo_midi_path}
            </div>
          )}
          {log.tempo_confidence && (
            <div style={{ marginTop: 10 }}>
              <strong>Confidence:</strong> {log.tempo_confidence.confidence?.toUpperCase() || ""}
              <div style={{ fontSize: 12, color: "rgba(255,255,255,0.7)" }}>
                median residual ≈ {Math.round(log.tempo_confidence.median_residual_ms)} ms · p95 ≈
                {" "}
                {Math.round(log.tempo_confidence.p95_residual_ms)} ms
              </div>
            </div>
          )}
          {log.tempo_info && (
            <div style={{ marginTop: 10, fontSize: 12 }}>
              TPB: <b>{log.tempo_info.ticks_per_beat}</b> · Tempo events: <b>{log.tempo_info.tempo_events}</b> · Time sig
              events: <b>{log.tempo_info.time_signatures}</b>
            </div>
          )}
        </div>
      )}

      {log && (
        <div className="card">
          <h3>Last Result (raw)</h3>
          <pre>{JSON.stringify(log, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
