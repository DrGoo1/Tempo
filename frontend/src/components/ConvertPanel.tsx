import React, { useState } from "react";
import { postForm } from "../api";
import { useSessionStore } from "../store";

export default function ConvertPanel(props: {
  apiToken: string;
  stereo: File | null;
  tempoMidi: File | null;
  onResult: (r: any) => void;
}) {
  const { apiToken, stereo, tempoMidi, onResult } = props;
  const [quality, setQuality] = useState<"fast" | "balanced" | "best" | "max">("best");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const drumTargetMapId = useSessionStore((s) => s.drumTargetMapId);
  const tempoMode = useSessionStore((s) => s.tempoMode);
  const tempoAutoStrategy = useSessionStore((s) => s.tempoAutoStrategy);
  const tempoAutoEscalate = useSessionStore((s) => s.tempoAutoEscalate);
  const midiType = useSessionStore((s) => s.midiType);
  const tempoOptional = tempoMode !== "uploaded" && tempoMode !== "manual";

  async function run() {
    setErr(null);
    if (!apiToken || !stereo || (!tempoOptional && !tempoMidi)) {
      setErr("Need API token, stereo file, and tempo MIDI when using uploaded/manual tempo modes.");
      return;
    }
    const form = new FormData();
    form.append("api_token", apiToken);
    form.append("audio", stereo);
    if (tempoMidi) {
      form.append("tempo_midi", tempoMidi);
    }
    form.append("tempo_mode", tempoMode);
    form.append("auto_strategy", tempoAutoStrategy);
    form.append("auto_escalate", tempoAutoEscalate ? "1" : "0");
    form.append("drumsep_quality", quality);
    form.append("target_map_id", drumTargetMapId);
    form.append("midi_type", String(midiType));

    setBusy(true);
    try {
      const js = await postForm("/pipeline/stereo_to_sd3", form);
      onResult(js);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h3>Convert (One-button)</h3>
      <div className="row">
        <label>DrumSep Quality</label>
        <select value={quality} onChange={(e) => setQuality(e.target.value as any)}>
          <option value="fast">Fast</option>
          <option value="balanced">Balanced</option>
          <option value="best">Best (default)</option>
          <option value="max">Max</option>
        </select>
        <button
          onClick={run}
          disabled={busy || !apiToken || !stereo || (!tempoOptional && !tempoMidi)}
        >
          {busy ? "Running..." : "Convert"}
        </button>
      </div>
      <small>
        Pipeline: Ensemble → DrumSep → SD3 MIDI (HH CC4). Tempo mode: {tempoMode} · Strategy: {tempoAutoStrategy}
        {tempoOptional ? " (auto builds map)" : " (requires uploaded conductor)"}
      </small>
      <small>
        Target map: {drumTargetMapId} · MIDI Format: {midiType === 1 ? "Type 1" : "Type 0"}
      </small>
      {err && (
        <div>
          <small style={{ color: "crimson" }}>{err}</small>
        </div>
      )}
    </div>
  );
}
