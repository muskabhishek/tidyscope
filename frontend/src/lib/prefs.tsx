import { createContext, useContext, useEffect, type ReactNode } from "react";

import { usePersistentState } from "./hooks";
import type { Mode } from "./types";

export type Theme = "system" | "light" | "dark";

interface Prefs {
  mode: Mode;
  setMode: (m: Mode) => void;
  theme: Theme;
  setTheme: (t: Theme) => void;
}

const PrefsContext = createContext<Prefs | null>(null);

export function PrefsProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = usePersistentState<Mode>("mode", "learn");
  const [theme, setTheme] = usePersistentState<Theme>("theme", "system");

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "system") delete root.dataset.theme;
    else root.dataset.theme = theme;
  }, [theme]);

  return <PrefsContext.Provider value={{ mode, setMode, theme, setTheme }}>{children}</PrefsContext.Provider>;
}

export function usePrefs(): Prefs {
  const ctx = useContext(PrefsContext);
  if (!ctx) throw new Error("usePrefs must be used inside PrefsProvider");
  return ctx;
}

export const MODE_INFO: Record<Mode, { label: string; hint: string }> = {
  learn: { label: "Learn", hint: "Explains every step and why it matters" },
  analyst: { label: "Analyst", hint: "Dense stats, code and exports" },
  business: { label: "Business", hint: "Plain-language takeaways" },
};
