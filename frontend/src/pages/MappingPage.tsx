import React, { useEffect, useMemo, useState } from "react";
import Card from "../components/ui/Card";
import Button from "../components/ui/Button";
import Select from "../components/ui/Select";
import Toggle from "../components/ui/Toggle";
import { useSessionStore } from "../store";
import { listMaps, loadMap, saveMap, deleteMap, compileMap, MapMeta } from "../mapsApi";

declare global {
  interface TrackscribeApi {
    onMidiIn?: (cb: (message: MidiInMessage) => void) => () => void;
  }
  interface Window {
    trackscribe?: TrackscribeApi;
  }
}

type MidiInMessage =
  | { type: "note_on"; note: number; velocity: number; channel?: number }
  | { type: "cc"; cc: number; value: number; channel?: number };

const ARTICULATIONS: { key: string; label: string; group: string; kind: "note" | "cc"; recommended?: boolean }[] = [
  { key: "kick_hit", label: "Kick: Hit", group: "Kick", kind: "note", recommended: true },
  { key: "snare_center", label: "Snare: Center", group: "Snare", kind: "note", recommended: true },
  { key: "snare_rimshot", label: "Snare: Rimshot", group: "Snare", kind: "note" },
  { key: "snare_sidestick", label: "Snare: Sidestick", group: "Snare", kind: "note" },
  { key: "hihat_openness_cc", label: "Hi-Hat: Openness (CC)", group: "Hi-Hat", kind: "cc", recommended: true },
  { key: "hihat_closed_tip", label: "Hi-Hat: Closed Tip", group: "Hi-Hat", kind: "note", recommended: true },
  { key: "hihat_closed_edge", label: "Hi-Hat: Closed Edge", group: "Hi-Hat", kind: "note" },
  { key: "hihat_pedal_closed", label: "Hi-Hat: Pedal Closed", group: "Hi-Hat", kind: "note" },
  { key: "hihat_open_edge_0", label: "Hi-Hat: Open Edge (basic)", group: "Hi-Hat", kind: "note" },
  { key: "ride_bow_tip_1", label: "Ride: Bow", group: "Ride", kind: "note" },
  { key: "ride_bell_tip", label: "Ride: Bell", group: "Ride", kind: "note" },
  { key: "crash_1_crash", label: "Crash 1: Crash", group: "Crashes", kind: "note" },
];

export default function MappingPage() {
  const [metas, setMetas] = useState<MapMeta[]>([]);
  const [selectedId, setSelectedId] = useState<string>("builtin:sd3_default");
  const [mapObj, setMapObj] = useState<any>(null);
  const [filter, setFilter] = useState("");
  const [recommendedOnly, setRecommendedOnly] = useState(false);
  const [selectedKey, setSelectedKey] = useState<string>(ARTICULATIONS[0].key);
  const [learnMode, setLearnMode] = useState<null | "note" | "cc">(null);
  const [compileWarnings, setCompileWarnings] = useState<string[]>([]);
  const [collisions, setCollisions] = useState<any[]>([]);
  const setDrumTargetMapId = useSessionStore((s) => s.setDrumTargetMapId);

  useEffect(() => {
    (async () => {
      const list = await listMaps();
      setMetas(list);
    })();
  }, []);

  useEffect(() => {
    (async () => {
      const loaded = await loadMap(selectedId);
      setMapObj(loaded);
      setDrumTargetMapId(selectedId);
      const compiled = await compileMap(loaded);
      setCompileWarnings(compiled.warnings || []);
      setCollisions(compiled.collisions || []);
    })();
  }, [selectedId, setDrumTargetMapId]);

  useEffect(() => {
    const handler = (msg: MidiInMessage) => {
      if (!learnMode || !mapObj) return;
      const art = ARTICULATIONS.find((a) => a.key === selectedKey);
      if (!art) return;
      if (learnMode === "note" && msg.type === "note_on" && art.kind === "note") {
        const notes = { ...(mapObj.notes ?? {}) };
        notes[selectedKey] = msg.note;
        const next = { ...mapObj, notes };
        setMapObj(next);
        refreshCompile(next);
        setLearnMode(null);
      }
      if (learnMode === "cc" && msg.type === "cc" && art.kind === "cc") {
        const cc = { ...(mapObj.cc ?? {}) };
        cc[selectedKey] = { ...(cc[selectedKey] ?? {}), cc: msg.cc, min: 0, max: 127, invert: false, curve: "linear" };
        const next = { ...mapObj, cc };
        setMapObj(next);
        refreshCompile(next);
        setLearnMode(null);
      }
    };

    const unsubscribe = window.trackscribe?.onMidiIn?.(handler);
    return () => {
      if (typeof unsubscribe === "function") unsubscribe();
    };
  }, [learnMode, mapObj, selectedKey]);

  const filteredArts = useMemo(() => {
    let list = ARTICULATIONS;
    if (recommendedOnly) {
      list = list.filter((a) => a.recommended);
    }
    if (filter.trim()) {
      const q = filter.toLowerCase();
      list = list.filter((a) => a.label.toLowerCase().includes(q) || a.key.toLowerCase().includes(q));
    }
    return list;
  }, [filter, recommendedOnly]);

  const selectedArt = ARTICULATIONS.find((a) => a.key === selectedKey) ?? ARTICULATIONS[0];

  function currentAssignment(): string {
    if (!mapObj) return "—";
    if (selectedArt.kind === "cc") {
      const spec = mapObj.cc?.[selectedKey];
      return spec ? `CC${spec.cc ?? 4}` : "—";
    }
    const value = mapObj.notes?.[selectedKey];
    return value === undefined ? "—" : String(value);
  }

  async function refreshCompile(next: any) {
    const compiled = await compileMap(next);
    setCompileWarnings(compiled.warnings || []);
    setCollisions(compiled.collisions || []);
  }

  async function saveAsUserMap() {
    if (!mapObj) return;
    const name = window.prompt("Save map as…", mapObj.name || "My Map");
    if (!name) return;
    const id = await saveMap(name, { ...mapObj, name });
    const updated = await listMaps();
    setMetas(updated);
    setSelectedId(id);
  }

  async function deleteSelected() {
    if (!selectedId.startsWith("user:")) {
      window.alert("Only user maps can be deleted.");
      return;
    }
    if (!window.confirm(`Delete ${selectedId}?`)) return;
    await deleteMap(selectedId);
    const updated = await listMaps();
    setMetas(updated);
    setSelectedId("builtin:sd3_default");
  }

  async function exportJson() {
    if (!mapObj) return;
    const blob = new Blob([JSON.stringify(mapObj, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${(mapObj.name || "map").replace(/\s+/g, "_")}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  async function importJson(file: File) {
    const text = await file.text();
    const js = JSON.parse(text);
    setMapObj(js);
    await refreshCompile(js);
  }

  async function updateNoteValue(value: string) {
    if (!mapObj) return;
    const notes = { ...(mapObj.notes ?? {}) };
    const trimmed = value.trim();
    if (!trimmed) {
      delete notes[selectedKey];
    } else if (/^\d+$/.test(trimmed)) {
      notes[selectedKey] = parseInt(trimmed, 10);
    } else {
      notes[selectedKey] = trimmed;
    }
    const next = { ...mapObj, notes };
    setMapObj(next);
    await refreshCompile(next);
  }

  async function updateCCNumber(value: string) {
    if (!mapObj) return;
    const cc = { ...(mapObj.cc ?? {}) };
    const ccNum = parseInt(value, 10);
    cc[selectedKey] = { ...(cc[selectedKey] ?? {}), cc: Number.isNaN(ccNum) ? 4 : ccNum, min: 0, max: 127, invert: false, curve: "linear" };
    const next = { ...mapObj, cc };
    setMapObj(next);
    await refreshCompile(next);
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1.5fr", gap: 16 }}>
      <Card
        title="Target Mapping"
        subtitle="Pick a target drum library map; create custom maps via MIDI Learn."
        right={
          <Select
            label="Map"
            value={selectedId}
            onChange={setSelectedId}
            options={metas.map((m) => ({ value: m.id, label: `${m.name} (${m.scope})` }))}
          />
        }
      >
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Search articulations…"
            style={{
              flex: 1,
              minWidth: 220,
              padding: "10px 12px",
              borderRadius: 14,
              border: "1px solid var(--stroke)",
              background: "rgba(255,255,255,.04)",
              color: "inherit",
            }}
          />
          <Toggle label="Recommended only" value={recommendedOnly} onChange={setRecommendedOnly} />
          <Button variant="ghost" onClick={exportJson}>
            Export
          </Button>
          <label style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <input
              type="file"
              accept=".json"
              style={{ display: "none" }}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) importJson(file);
              }}
            />
            <Button variant="ghost">Import</Button>
          </label>
        </div>

        <div className="hr" style={{ margin: "14px 0" }} />

        <div style={{ display: "grid", gap: 8, maxHeight: "55vh", overflowY: "auto" }}>
          {filteredArts.map((art) => {
            const mapped = art.kind === "cc" ? !!mapObj?.cc?.[art.key] : mapObj?.notes?.[art.key] !== undefined;
            return (
              <button
                key={art.key}
                onClick={() => setSelectedKey(art.key)}
                style={{
                  textAlign: "left",
                  padding: "10px 12px",
                  borderRadius: 14,
                  border: `1px solid ${selectedKey === art.key ? "rgba(123,70,255,.3)" : "var(--stroke)"}`,
                  background: selectedKey === art.key ? "rgba(123,70,255,.12)" : "rgba(255,255,255,.03)",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", gap: 10 }}>
                  <div style={{ fontWeight: 800 }}>{art.label}</div>
                  <div style={{ fontSize: 12, color: mapped ? "rgba(46,229,157,.95)" : "rgba(255,255,255,.55)" }}>
                    {mapped ? "Mapped" : "—"}
                  </div>
                </div>
                <div style={{ fontSize: 12, opacity: 0.7, fontFamily: "var(--font-mono)", marginTop: 2 }}>{art.key}</div>
              </button>
            );
          })}
        </div>

        <div className="hr" style={{ margin: "14px 0" }} />

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <Button variant="gold" onClick={saveAsUserMap}>
            Save As…
          </Button>
          <Button variant="ghost" onClick={deleteSelected} disabled={!selectedId.startsWith("user:")}>
            Delete
          </Button>
        </div>
      </Card>

      <Card
        title="Mapping Editor"
        subtitle="Assign MIDI notes or pitch labels. C4=60. MIDI Learn captures the next event."
        right={
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <Button
              variant={learnMode ? "gold" : "ghost"}
              onClick={() => {
                if (selectedArt.kind === "cc") {
                  setLearnMode(learnMode ? null : "cc");
                } else {
                  setLearnMode(learnMode ? null : "note");
                }
              }}
            >
              {learnMode ? "Stop Learn" : "MIDI Learn"}
            </Button>
            <Button variant="primary" onClick={() => mapObj && refreshCompile(mapObj)}>
              Validate
            </Button>
          </div>
        }
      >
        <div style={{ display: "grid", gap: 12 }}>
          <div style={{ padding: 12, borderRadius: 16, border: "1px solid var(--stroke)", background: "rgba(255,255,255,.03)" }}>
            <div style={{ fontWeight: 800 }}>{selectedArt.label}</div>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 12, opacity: 0.75, marginTop: 4 }}>{selectedArt.key}</div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div style={{ padding: 12, borderRadius: 16, border: "1px solid var(--stroke)", background: "rgba(255,255,255,.03)" }}>
              <div style={{ fontSize: 12, opacity: 0.7 }}>Assigned</div>
              <div style={{ marginTop: 6, fontFamily: "var(--font-mono)" }}>{currentAssignment()}</div>

              {selectedArt.kind === "note" ? (
                <>
                  <div style={{ fontSize: 12, opacity: 0.7, marginTop: 10 }}>Set note as integer (0–127) or pitch label.</div>
                  <input
                    defaultValue={mapObj?.notes?.[selectedKey] ?? ""}
                    key={`${selectedKey}-${mapObj?.notes?.[selectedKey] ?? ""}`}
                    onBlur={(e) => updateNoteValue(e.target.value)}
                    placeholder="e.g. 38 or D1"
                    style={{
                      marginTop: 8,
                      width: "100%",
                      padding: "10px 12px",
                      borderRadius: 14,
                      border: "1px solid var(--stroke)",
                      background: "rgba(255,255,255,.04)",
                      color: "inherit",
                      fontFamily: "var(--font-mono)",
                    }}
                  />
                </>
              ) : (
                <>
                  <div style={{ fontSize: 12, opacity: 0.7, marginTop: 10 }}>CC Number</div>
                  <input
                    defaultValue={mapObj?.cc?.[selectedKey]?.cc ?? 4}
                    key={`${selectedKey}-${mapObj?.cc?.[selectedKey]?.cc ?? 4}`}
                    onBlur={(e) => updateCCNumber(e.target.value)}
                    placeholder="4"
                    style={{
                      marginTop: 8,
                      width: "100%",
                      padding: "10px 12px",
                      borderRadius: 14,
                      border: "1px solid var(--stroke)",
                      background: "rgba(255,255,255,.04)",
                      color: "inherit",
                      fontFamily: "var(--font-mono)",
                    }}
                  />
                </>
              )}

              <div style={{ marginTop: 10, display: "flex", gap: 10, flexWrap: "wrap" }}>
                <Button
                  variant="ghost"
                  onClick={async () => {
                    if (!mapObj) return;
                    if (selectedArt.kind === "note") {
                      const notes = { ...(mapObj.notes ?? {}) };
                      delete notes[selectedKey];
                      const next = { ...mapObj, notes };
                      setMapObj(next);
                      await refreshCompile(next);
                    } else {
                      const cc = { ...(mapObj.cc ?? {}) };
                      delete cc[selectedKey];
                      const next = { ...mapObj, cc };
                      setMapObj(next);
                      await refreshCompile(next);
                    }
                  }}
                >
                  Clear
                </Button>
              </div>
            </div>

            <div style={{ padding: 12, borderRadius: 16, border: "1px solid rgba(245,197,66,.25)", background: "rgba(245,197,66,.06)" }}>
              <div style={{ fontWeight: 800, color: "rgba(245,197,66,.95)" }}>Validation</div>
              <div style={{ fontSize: 12, marginTop: 8 }}>
                {learnMode ? `Learn mode ON (${learnMode.toUpperCase()}) — trigger the articulation…` : "Learn mode OFF."}
              </div>
              <div style={{ marginTop: 10, fontSize: 12 }}>
                <div style={{ fontWeight: 800, marginBottom: 6 }}>Warnings</div>
                {compileWarnings.length === 0 ? (
                  <div style={{ color: "rgba(46,229,157,.95)" }}>No warnings.</div>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {compileWarnings.slice(0, 8).map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                )}
              </div>
              <div style={{ marginTop: 10, fontSize: 12 }}>
                <div style={{ fontWeight: 800, marginBottom: 6 }}>Collisions</div>
                {collisions.length === 0 ? (
                  <div style={{ color: "rgba(46,229,157,.95)" }}>None detected.</div>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {collisions.slice(0, 6).map((col, idx) => (
                      <li key={idx}>note {col.note}: {col.keys.join(", ")}</li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}
