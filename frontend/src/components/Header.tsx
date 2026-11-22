import { APP_NAME } from "../config";
import { MODE_INFO, usePrefs, type Theme } from "../lib/prefs";
import type { Mode } from "../lib/types";
import { IconMonitor, IconMoon, IconSun } from "./icons";
import { Segmented } from "./ui";

const THEME_NEXT: Record<Theme, Theme> = { system: "light", light: "dark", dark: "system" };
const THEME_ICON = { system: IconMonitor, light: IconSun, dark: IconMoon };

export function Header() {
  const { mode, setMode, theme, setTheme } = usePrefs();
  const ThemeIcon = THEME_ICON[theme];

  return (
    <header className="sticky top-0 z-20 border-b border-line bg-surface/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <a href="#/" className="flex items-center gap-2 font-semibold text-ink">
          <svg width="24" height="24" viewBox="0 0 32 32" aria-hidden="true">
            <rect width="32" height="32" rx="8" fill="var(--accent)" />
            <path d="M9 22V14M16 22V9M23 22v-5" stroke="white" strokeWidth="3" strokeLinecap="round" />
          </svg>
          <span className="hidden sm:inline">{APP_NAME}</span>
        </a>

        <div className="flex items-center gap-2">
          <Segmented<Mode>
            label="Explanation style"
            value={mode}
            onChange={setMode}
            size="sm"
            options={(Object.keys(MODE_INFO) as Mode[]).map((m) => ({
              value: m,
              label: MODE_INFO[m].label,
              title: MODE_INFO[m].hint,
            }))}
          />
          <button
            type="button"
            onClick={() => setTheme(THEME_NEXT[theme])}
            className="rounded-lg p-1.5 text-ink-2 hover:bg-surface-2 hover:text-ink"
            aria-label={`Theme: ${theme}. Switch to ${THEME_NEXT[theme]}`}
            title={`Theme: ${theme}`}
          >
            <ThemeIcon size={18} />
          </button>
        </div>
      </div>
    </header>
  );
}
