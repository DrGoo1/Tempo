import React, { createContext, useContext, useMemo, useState } from "react";

type TempoMode = "auto" | "fast" | "best" | "uploaded" | "hybrid" | "manual";
type TempoAutoStrategy = "fast_first" | "best_first";
type MidiType = 0 | 1;

type SessionState = {
  drumTargetMapId: string;
  setDrumTargetMapId: (id: string) => void;
  tempoMode: TempoMode;
  setTempoMode: (mode: TempoMode) => void;
  tempoAutoStrategy: TempoAutoStrategy;
  setTempoAutoStrategy: (mode: TempoAutoStrategy) => void;
  tempoAutoEscalate: boolean;
  setTempoAutoEscalate: (flag: boolean) => void;
  midiType: MidiType;
  setMidiType: (value: MidiType) => void;
};

const SessionStoreContext = createContext<SessionState | null>(null);

export function SessionStoreProvider({ children }: { children: React.ReactNode }) {
  const [drumTargetMapId, setDrumTargetMapId] = useState<string>("builtin:sd3_default");
  const [tempoMode, setTempoMode] = useState<TempoMode>("auto");
  const [tempoAutoStrategy, setTempoAutoStrategy] = useState<TempoAutoStrategy>("fast_first");
  const [tempoAutoEscalate, setTempoAutoEscalate] = useState<boolean>(true);
  const [midiType, setMidiType] = useState<MidiType>(1);

  const value = useMemo<SessionState>(
    () => ({
      drumTargetMapId,
      setDrumTargetMapId,
      tempoMode,
      setTempoMode,
      tempoAutoStrategy,
      setTempoAutoStrategy,
      tempoAutoEscalate,
      setTempoAutoEscalate,
      midiType,
      setMidiType,
    }),
    [
      drumTargetMapId,
      tempoMode,
      tempoAutoStrategy,
      tempoAutoEscalate,
      midiType,
    ]
  );

  return <SessionStoreContext.Provider value={value}>{children}</SessionStoreContext.Provider>;
}

export function useSessionStore<T>(selector: (state: SessionState) => T): T {
  const ctx = useContext(SessionStoreContext);
  if (!ctx) throw new Error("useSessionStore must be used within SessionStoreProvider");
  return selector(ctx);
}
