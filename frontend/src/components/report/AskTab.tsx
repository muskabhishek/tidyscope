import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "../../lib/api";
import { filterText, useFilters } from "../../lib/filters";
import { readSession, usePersistentState, writeSession } from "../../lib/hooks";
import { usePrefs } from "../../lib/prefs";
import type { ChatAnswer, Mode } from "../../lib/types";
import { ChartView } from "../charts/RelationCharts";
import { IconCopy } from "../icons";
import { Button, Card, cx, LevelIcon, Spinner } from "../ui";

interface Turn {
  id: number;
  question: string;
  answer?: ChatAnswer;
  error?: string;
}

const INTRO: Record<Mode, string> = {
  learn:
    "Ask a question in plain words. You'll see how it was understood, the answer, a chart, and the pandas code that computed it — a good way to learn the code behind each question.",
  analyst: "Plain-language queries → pandas. Each answer shows the parsed intent and the exact code.",
  business: "Ask anything about your data in everyday language — for example averages, counts or comparisons.",
};

export function AskTab({ id }: { id: string }) {
  const { mode } = usePrefs();
  const { filters } = useFilters();
  const storageKey = `chat:${id}`;
  const [turns, setTurns] = useState<Turn[]>(() => readSession<Turn[]>(storageKey, []));
  const [input, setInput] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  // the same verified questions as the Overview (cached under the same key)
  const questions = useQuery({ queryKey: ["questions", id], queryFn: () => api.questions(id), staleTime: 5 * 60_000 });
  const starters = (questions.data ?? []).slice(0, 8).map((q) => q.question);

  // Effects must return nothing (or a cleanup fn) — newer browsers return a Promise from scrollIntoView.
  useEffect(() => {
    writeSession(storageKey, turns.filter((t) => t.answer || t.error));
  }, [storageKey, turns]);
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length]);

  const ask = useMutation({
    mutationFn: ({ question }: { question: string; turnId: number }) => api.ask(id, question, filters),
    onSuccess: (answer, { turnId }) => setTurns((ts) => ts.map((t) => (t.id === turnId ? { ...t, answer } : t))),
    onError: (err, { turnId }) =>
      setTurns((ts) => ts.map((t) => (t.id === turnId ? { ...t, error: (err as Error).message } : t))),
  });

  const send = (question: string) => {
    const q = question.trim();
    if (!q || ask.isPending) return;
    const turnId = Date.now();
    setTurns((ts) => [...ts, { id: turnId, question: q }]);
    setInput("");
    ask.mutate({ question: q, turnId });
  };

  // A question picked on the Overview arrives here and is answered straight away — exactly once.
  const handledPending = useRef(false);
  useEffect(() => {
    if (handledPending.current) return;
    handledPending.current = true;
    const pendingKey = `chat-pending:${id}`;
    const pending = readSession<string | null>(pendingKey, null);
    if (!pending) return;
    try {
      sessionStorage.removeItem(pendingKey);
    } catch {
      /* storage blocked: nothing to clean up */
    }
    send(pending);
    // run once on arrival; `send` is stable enough for a one-off call
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    send(input);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {turns.length === 0 ? (
        <Card className="p-5">
          <h2 className="font-semibold">Ask your data</h2>
          <p className="mt-1 text-sm text-ink-2">{INTRO[mode]}</p>
          <p className="mt-3 text-xs text-ink-3">
            Answers are computed with rules and pandas on your cleaned data — no AI model reads your data, so questions it
            can't match are answered with “I couldn't match that” instead of a guess.
          </p>
          <Chips items={starters} onPick={send} disabled={ask.isPending} />
        </Card>
      ) : (
        <div className="flex justify-end">
          <Button variant="ghost" onClick={() => setTurns([])}>
            Clear conversation
          </Button>
        </div>
      )}

      <ol className="space-y-4" aria-live="polite">
        {turns.map((t) => (
          <li key={t.id} className="space-y-2">
            <div className="flex justify-end">
              <div className="max-w-[85%] rounded-2xl rounded-br-md bg-accent px-3.5 py-2 text-sm text-white">{t.question}</div>
            </div>
            {t.answer ? (
              <AnswerCard a={t.answer} mode={mode} onPick={send} busy={ask.isPending} />
            ) : t.error ? (
              <Card className="flex gap-2 p-4 text-sm">
                <LevelIcon level="critical" /> {t.error}
              </Card>
            ) : (
              <Card className="flex items-center gap-2 p-4 text-sm text-ink-2">
                <Spinner size={14} /> Working it out…
              </Card>
            )}
          </li>
        ))}
      </ol>
      <div ref={endRef} />

      {filters.length > 0 && (
        <p className="text-center text-xs text-ink-3">
          Answers use only rows where {filters.map(filterText).join(" · ")} —{" "}
          <a href={`#/s/${id}/explore`} className="underline hover:text-ink">
            see them in Explore
          </a>
        </p>
      )}
      <form onSubmit={onSubmit} className="sticky bottom-3 z-10 flex gap-2 rounded-2xl border border-line bg-surface p-2 shadow-lg">
        <label htmlFor="chat-input" className="sr-only">
          Ask a question about the data
        </label>
        <input
          id="chat-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          maxLength={500}
          autoComplete="off"
          placeholder={starters[0] ? `e.g. ${starters[0]}` : "Ask a question about the data"}
          className="min-w-0 flex-1 bg-transparent px-2 text-sm outline-none placeholder:text-ink-3"
        />
        <Button type="submit" variant="primary" disabled={!input.trim() || ask.isPending}>
          {ask.isPending ? <Spinner size={14} /> : null} Ask
        </Button>
      </form>
    </div>
  );
}

function Chips({ items, onPick, disabled }: { items: string[]; onPick: (q: string) => void; disabled?: boolean }) {
  if (!items.length) return null;
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {items.map((s) => (
        <button
          key={s}
          type="button"
          disabled={disabled}
          onClick={() => onPick(s)}
          className="rounded-full border border-line bg-surface px-3 py-1 text-left text-xs text-ink-2 hover:border-accent hover:text-ink disabled:opacity-50"
        >
          {s}
        </button>
      ))}
    </div>
  );
}

type CodeLang = "pandas" | "sql";

/** pandas / SQL tabs with a copy button for the visible one. The language choice is remembered. */
function CodeBlock({ pandas, sql }: { pandas: string | null; sql: string | null }) {
  const [lang, setLang] = usePersistentState<CodeLang>("chat-code-lang", "pandas");
  const [copied, setCopied] = useState(false);
  const active: CodeLang = lang === "sql" && sql ? "sql" : pandas ? "pandas" : "sql";
  const text = active === "sql" ? sql : pandas;
  if (!text) return null;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked */
    }
  };
  return (
    <div className="overflow-hidden rounded-lg bg-surface-2">
      <div className="flex items-center gap-1 border-b border-line px-2 pt-1.5">
        {(["pandas", "sql"] as CodeLang[])
          .filter((l) => (l === "sql" ? sql : pandas))
          .map((l) => (
            <button
              key={l}
              type="button"
              onClick={() => setLang(l)}
              aria-pressed={active === l}
              className={cx(
                "-mb-px border-b-2 px-2 pb-1 text-xs font-medium",
                active === l ? "border-accent text-ink" : "border-transparent text-ink-3 hover:text-ink",
              )}
            >
              {l === "sql" ? "SQL" : "pandas"}
            </button>
          ))}
        {active === "sql" && <span className="ml-1 pb-1 text-[11px] text-ink-3">table “data” = your file</span>}
        <button
          type="button"
          onClick={copy}
          className="ml-auto mb-1 rounded p-1 text-ink-3 hover:bg-surface hover:text-ink"
          aria-label={copied ? "Copied" : `Copy ${active === "sql" ? "SQL" : "pandas code"}`}
          title={copied ? "Copied" : "Copy"}
        >
          <IconCopy size={14} />
        </button>
      </div>
      <pre className="overflow-x-auto p-3 font-mono text-xs leading-relaxed text-ink">{text}</pre>
    </div>
  );
}

function AnswerCard({ a, mode, onPick, busy }: { a: ChatAnswer; mode: Mode; onPick: (q: string) => void; busy: boolean }) {
  const code = (a.code || a.sql) && <CodeBlock pandas={a.code} sql={a.sql ?? null} />;

  return (
    <Card className={cx("p-4", !a.ok && "border-dashed")}>
      <div className="mb-1.5 text-xs text-ink-3">
        {a.ok ? "I read this as: " : ""}
        <span className="text-ink-2">{a.understood}</span>
      </div>
      <p className="text-[15px] leading-relaxed">{a.answer[mode]}</p>
      {a.chart && (
        <div className="mt-4">
          <ChartView chart={a.chart} />
        </div>
      )}
      {a.table && a.table.rows.length > 0 && <AnswerTable table={a.table} />}
      {mode === "learn" && code && <div className="mt-3">{code}</div>}
      {mode === "analyst" && code && (
        <details className="mt-3">
          <summary className="cursor-pointer text-xs font-medium text-ink-3 select-none hover:text-ink">
            Code (pandas{a.sql ? " · SQL" : ""})
          </summary>
          <div className="mt-2">{code}</div>
        </details>
      )}
      <Chips items={a.suggestions} onPick={onPick} disabled={busy} />
    </Card>
  );
}

function AnswerTable({ table }: { table: NonNullable<ChatAnswer["table"]> }) {
  const [all, setAll] = useState(false);
  const rows = all ? table.rows : table.rows.slice(0, 8);
  return (
    <div className="mt-3">
      <div className="overflow-x-auto">
        <table className="w-full text-xs tabular">
          <thead>
            <tr className="text-ink-3">
              {table.columns.map((c, i) => (
                <th key={c} className={cx("border-b border-line py-1 font-medium", i === 0 ? "pr-3 text-left" : "px-2 text-right")}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-b border-line last:border-0">
                {r.map((v, j) => (
                  <td key={j} className={cx("py-1", j === 0 ? "pr-3 text-ink-2" : "px-2 text-right")}>
                    {typeof v === "number" ? v.toLocaleString("en-US", { maximumFractionDigits: 3 }) : v}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {table.rows.length > 8 && (
        <button type="button" onClick={() => setAll(!all)} className="mt-1 text-xs font-medium text-ink-3 hover:text-ink">
          {all ? "Show fewer" : `Show all ${table.rows.length} rows`}
        </button>
      )}
    </div>
  );
}
