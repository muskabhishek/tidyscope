import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";

import { STAGES } from "../config";
import { api } from "../lib/api";
import { useRecentSessions, useSessionStream } from "../lib/hooks";
import type { SessionSummary } from "../lib/types";
import { IconCheck } from "./icons";
import { Report } from "./report/Report";
import { Button, Card, cx, ErrorBox, Spinner } from "./ui";

interface Props {
  id: string;
  tab: string | null;
  sub: string | null;
  navigate: (path: string) => void;
}

export function SessionPage({ id, tab, sub, navigate }: Props) {
  const { summary, error } = useSessionStream(id);
  const recent = useRecentSessions();
  const ready = summary?.status === "ready";
  const analysis = useQuery({ queryKey: ["analysis", id], queryFn: () => api.analysis(id), enabled: ready });
  const { remove } = recent;

  useEffect(() => {
    if (error?.status === 404) remove(id);
  }, [error, id, remove]);

  const home = (
    <Button variant="primary" onClick={() => navigate("/")}>
      Analyse another file
    </Button>
  );

  if (error) {
    return error.status === 404 ? (
      <ErrorBox title="Analysis not found" message="It may have been deleted. Upload the file again to start over." action={home} />
    ) : (
      <ErrorBox title="Lost contact with the server" message={error.message} action={home} />
    );
  }
  if (summary?.status === "error") {
    return <ErrorBox title={`We couldn't read “${summary.filename}”`} message={summary.error ?? "Unknown error."} action={home} />;
  }
  if (ready && analysis.data) {
    return <Report id={id} analysis={analysis.data} tab={tab} sub={sub} navigate={navigate} />;
  }
  if (analysis.isError) {
    return <ErrorBox title="Couldn't load the results" message={(analysis.error as Error).message} action={home} />;
  }
  return <Progress summary={summary} />;
}

function Progress({ summary }: { summary: SessionSummary | null }) {
  const current = summary?.status === "ready" ? STAGES.length : STAGES.findIndex((s) => s.key === summary?.stage);
  const pct = Math.round((summary?.status === "ready" ? 1 : (summary?.progress ?? 0)) * 100);

  return (
    <Card className="mx-auto max-w-md p-6">
      <div className="text-sm text-ink-3">Analysing</div>
      <div className="truncate text-lg font-semibold">{summary?.filename ?? "…"}</div>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-accent-track" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full rounded-full bg-accent transition-[width] duration-300" style={{ width: `${Math.max(pct, 3)}%` }} />
      </div>
      <ol className="mt-5 space-y-2.5">
        {STAGES.map((s, i) => {
          const done = i < current;
          const active = i === current || (current === -1 && i === 0);
          return (
            <li key={s.key} className="flex items-center gap-2.5 text-sm">
              <span className="flex h-5 w-5 items-center justify-center">
                {done ? <IconCheck className="text-good" /> : active ? <Spinner size={15} /> : <span className="h-1.5 w-1.5 rounded-full bg-ink-3" />}
              </span>
              <span className={cx(done ? "text-ink-2" : active ? "font-medium text-ink" : "text-ink-3")}>{s.label}</span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
