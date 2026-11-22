import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api } from "../../lib/api";
import { usePrefs } from "../../lib/prefs";
import { groupSteps, stepImpact } from "../../lib/summary";
import type { Analysis, LogEntry, Mode, PlanStep } from "../../lib/types";
import { IconUndo } from "../icons";
import { Badge, Button, Card, cx, ErrorBox, LevelIcon, SectionTitle, Spinner, Switch } from "../ui";

const CONFIDENCE_LABEL = { high: "High confidence", medium: "Medium confidence", low: "Needs your judgement" };

const INTRO: Record<Mode, string> = {
  learn:
    "Every change we made is listed below with the reason behind it. Switch a step off and the data is rebuilt from your original file — nothing is ever lost. Steps we weren't sure about are left off for you to decide.",
  analyst: "Ordered cleaning plan. Toggling re-runs the whole plan on the raw data; generated code always mirrors the enabled steps.",
  business: "Here's what we changed and why. Anything uncertain has been left for you to decide.",
};

export function CleaningTab({ id, analysis: a }: { id: string; analysis: Analysis }) {
  const { mode } = usePrefs();
  const qc = useQueryClient();
  const onSuccess = (data: Analysis) => {
    qc.setQueryData(["analysis", id], data);
    qc.invalidateQueries({ queryKey: ["rows", id] });
    qc.invalidateQueries({ queryKey: ["models", id] });
    qc.invalidateQueries({ queryKey: ["relationship", id] });
  };
  const toggle = useMutation({
    mutationFn: ({ opId, enabled }: { opId: string; enabled: boolean }) => api.toggleStep(id, opId, enabled),
    onSuccess,
  });
  const reset = useMutation({ mutationFn: () => api.resetPlan(id), onSuccess });

  const { suggestions, applied, logById } = groupSteps(a.plan, a.log);
  const fixes = applied.filter((s) => s.kind !== "convert_type");
  const conversions = applied.filter((s) => s.kind === "convert_type");
  const busy = toggle.isPending || reset.isPending;

  const stepProps = {
    mode,
    busy,
    pendingId: toggle.isPending ? toggle.variables?.opId : undefined,
    onToggle: (opId: string, enabled: boolean) => toggle.mutate({ opId, enabled }),
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-3xl text-sm text-ink-2">{INTRO[mode]}</p>
        <Button onClick={() => reset.mutate()} disabled={busy}>
          {reset.isPending ? <Spinner size={14} /> : <IconUndo size={14} />} Reset to defaults
        </Button>
      </div>

      {(toggle.error || reset.error) && (
        <ErrorBox title="Couldn't update the cleaning plan" message={((toggle.error || reset.error) as Error).message} />
      )}

      {suggestions.length > 0 && (
        <section>
          <SectionTitle hint="Not applied — switch on to apply">Needs your decision</SectionTitle>
          <div className="space-y-3">
            {suggestions.map((s) => (
              <StepCard key={s.op_id} step={s} log={logById[s.op_id]} {...stepProps} />
            ))}
          </div>
        </section>
      )}

      <section>
        <SectionTitle hint={`${fixes.length} applied`}>Fixes applied</SectionTitle>
        {fixes.length ? (
          <div className="space-y-3">
            {fixes.map((s) => (
              <StepCard key={s.op_id} step={s} log={logById[s.op_id]} {...stepProps} />
            ))}
          </div>
        ) : (
          <p className="text-sm text-ink-3">No structural fixes were needed.</p>
        )}
      </section>

      {conversions.length > 0 && (
        <section>
          <SectionTitle hint={`${conversions.length} columns`}>Type conversions</SectionTitle>
          {mode === "learn" && (
            <p className="mb-3 text-sm text-ink-2">
              Files store everything as text. These steps turn each column into its proper kind — numbers, categories, dates — so
              it can be calculated with.
            </p>
          )}
          <Card>
            <ul className="divide-y divide-line">
              {conversions.map((s) => (
                <li key={s.op_id} className="flex items-center gap-3 px-4 py-2.5">
                  <Switch
                    checked={s.enabled}
                    disabled={busy}
                    label={s.title}
                    onChange={(v) => stepProps.onToggle(s.op_id, v)}
                  />
                  <span className="min-w-0 flex-1 text-sm">{s.title}</span>
                  {mode === "analyst" && <code className="hidden truncate text-xs text-ink-3 lg:block">{s.code}</code>}
                  {stepProps.pendingId === s.op_id && <Spinner size={14} />}
                  <LogStatus entry={logById[s.op_id]} kind={s.kind} />
                </li>
              ))}
            </ul>
          </Card>
        </section>
      )}
    </div>
  );
}

function StepCard({
  step,
  log,
  mode,
  busy,
  pendingId,
  onToggle,
}: {
  step: PlanStep;
  log?: LogEntry;
  mode: Mode;
  busy: boolean;
  pendingId?: string;
  onToggle: (opId: string, enabled: boolean) => void;
}) {
  return (
    <Card className={cx("p-4", !step.enabled && "border-dashed")}>
      <div className="flex gap-3">
        <div className="pt-0.5">
          <Switch checked={step.enabled} disabled={busy} label={step.title} onChange={(v) => onToggle(step.op_id, v)} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-medium">{step.title}</h3>
            {pendingId === step.op_id && <Spinner size={14} />}
          </div>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {mode !== "business" && <Badge tone={step.confidence === "low" ? "neutral" : "accent"}>{CONFIDENCE_LABEL[step.confidence]}</Badge>}
            <LogStatus entry={log} kind={step.kind} />
          </div>
          <p className="mt-2 text-sm leading-relaxed text-ink-2">{step.explanation[mode]}</p>
          {mode === "learn" && (
            <pre className="mt-3 overflow-x-auto rounded-lg bg-surface-2 p-3 font-mono text-xs leading-relaxed text-ink">{step.code}</pre>
          )}
          {mode === "analyst" && (
            <details className="mt-2">
              <summary className="cursor-pointer text-xs font-medium text-ink-3 select-none hover:text-ink">Code</summary>
              <pre className="mt-2 overflow-x-auto rounded-lg bg-surface-2 p-3 font-mono text-xs leading-relaxed text-ink">{step.code}</pre>
            </details>
          )}
        </div>
      </div>
    </Card>
  );
}

function LogStatus({ entry, kind }: { entry?: LogEntry; kind: string }) {
  if (entry?.status === "error") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-ink-2" title={entry.error ?? ""}>
        <LevelIcon level="critical" size={13} /> Failed: {entry.error}
      </span>
    );
  }
  const impact = stepImpact(kind, entry);
  return impact ? <Badge>{impact}</Badge> : null;
}
