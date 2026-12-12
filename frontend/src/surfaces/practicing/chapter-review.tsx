"use client"

/** A chapter's Review (human, 2026-12-08: the definition-matching Review was far too easy;
 *  Review questions are Claude's): practice MCQs — scenario questions that need the idea
 *  applied, never the exam's held-back pool. Each answer grades its skill, so the pack's
 *  spaced review schedules it.
 *
 *  Since 2026-12-11 (human): Review goes subchapter by subchapter, and each subchapter's pool
 *  is sized to its concepts (two questions per concept, written by the engine's
 *  process/packs/practice). "New set" leads with questions you haven't answered and says so
 *  when a subchapter's pool is used up, instead of reshuffling the same few. */

import Link from "next/link"
import { useState } from "react"
import { Button } from "@/kit/ui/button"
import { AsyncView, qk, useApi, useApiMutation } from "@/kit/data"
import { Note, Sheet } from "@/kit/study"
import { cn } from "@/kit/lib/utils"
import {
  buildPractice,
  fetchPack,
  fetchPractice,
  fetchPracticeOutline,
  type PackSummary,
  type PracticeSub,
} from "@/gateways/api/packs"
import { EmptySheet } from "@/surfaces/practicing/pack-shared"
import { QuestionCard } from "@/surfaces/practicing/question-card"

const SET = 10
const ALL = ""

const num = (sub: string) => sub.replace(/^toc:/, "")

export function ChapterReview({
  pack,
  packHref,
  onBuild,
  building,
  buildError,
}: {
  pack: PackSummary | undefined
  packHref: (key: string) => string
  onBuild: () => void
  building: boolean
  buildError: string | null
}) {
  const ready = pack?.status === "ready" || (pack != null && pack.ready > 0)
  const full = useApi(qk.pack(pack?.key ?? ""), (signal) => fetchPack(pack!.key, signal), {
    enabled: Boolean(pack && ready),
  })
  const unit = full.data?.units.find((u) => u.status === "ready")?.key

  if (!pack) {
    return (
      <Sheet title="Review questions">
        <p className="text-sm text-muted-foreground">
          Claude writes this chapter&apos;s review and exam questions once, from the chapter itself. It takes a few
          minutes.
        </p>
        <div>
          <Button onClick={onBuild} disabled={building}>
            {building ? "Starting…" : "Write the questions"}
          </Button>
        </div>
        {buildError && <p className="text-sm text-ink-danger">Couldn&apos;t start: {buildError}</p>}
      </Sheet>
    )
  }
  if (!ready) {
    return <EmptySheet>Claude is writing this chapter&apos;s questions. This page updates by itself.</EmptySheet>
  }
  if (!unit) {
    return <p className="text-muted-foreground">{full.status === "error" ? "Couldn't load the chapter." : "Loading…"}</p>
  }
  return <ReviewBySubchapter packKey={pack.key} unit={unit} packHref={packHref(pack.key)} />
}

function ReviewBySubchapter({ packKey, unit, packHref }: { packKey: string; unit: string; packHref: string }) {
  const outline = useApi(qk.packPracticeOutline(packKey, unit), (signal) => fetchPracticeOutline(packKey, unit, signal), {
    poll: (d) => (d?.building ? 10000 : false),
  })
  const write = useApiMutation(() => buildPractice(packKey), {
    invalidates: [qk.packPracticeOutline(packKey, unit)],
  })
  const [picked, setPicked] = useState<string | null>(null)

  return (
    <AsyncView q={outline} errorTitle="Couldn't load this chapter's review">
      {(o) => {
        const subs = o.subchapters.filter((s) => s.target > 0)
        const missing = subs.filter((s) => !s.written)
        const target = subs.reduce((a, s) => a + s.target, 0)
        const sub = picked ?? subs.find((s) => s.pool > s.seen)?.sub ?? ALL
        const current = subs.find((s) => s.sub === sub)
        return (
          <div className="flex flex-col gap-4">
            <Sheet
              title="By subchapter"
              description="Each subchapter gets two practice questions for every concept it teaches. Concepts it only previews are left to the subchapter that teaches them."
            >
              <div className="flex flex-col gap-1">
                <SubRow
                  label="All subchapters"
                  meta={`${subs.reduce((a, s) => a + s.pool, 0)} questions`}
                  active={sub === ALL}
                  onClick={() => setPicked(ALL)}
                />
                {subs.map((s) => (
                  <SubRow
                    key={s.sub}
                    label={`${num(s.sub)} ${s.title}`}
                    meta={subMeta(s)}
                    active={sub === s.sub}
                    onClick={() => setPicked(s.sub)}
                  />
                ))}
              </div>
              {o.building ? (
                <Note>
                  Claude is writing the subchapter questions
                  {o.progress?.total ? ` (${o.progress.done ?? 0} of ${o.progress.total} subchapters done)` : ""}. This
                  page updates by itself.
                </Note>
              ) : missing.length > 0 ? (
                <div className="flex flex-wrap items-center gap-3">
                  <Button size="sm" onClick={() => write.fire()} disabled={write.pending}>
                    {write.pending ? "Starting…" : `Write up to ${target} practice questions`}
                  </Button>
                  <span className="text-meta text-muted-foreground">
                    {missing.length} of {subs.length} subchapters have no pool of their own yet. Takes several minutes.
                  </span>
                  {write.error && <span className="text-sm text-ink-danger">Couldn&apos;t start: {write.error.message}</span>}
                </div>
              ) : null}
            </Sheet>
            <QuestionSet
              key={sub}
              packKey={packKey}
              unit={unit}
              sub={sub}
              title={current ? `${num(current.sub)} ${current.title}` : "All subchapters"}
              packHref={packHref}
              onNewSet={() => {
                setPicked(sub)
                outline.retry()
              }}
            />
          </div>
        )
      }}
    </AsyncView>
  )
}

function subMeta(s: PracticeSub) {
  const concepts =
    s.taught != null && s.taught < s.concepts ? `${s.taught} of ${s.concepts} concepts taught here` : `${s.concepts} concepts`
  if (s.error) return `${concepts} · writing failed`
  const qs = s.written ? `${s.pool} questions` : `${s.pool} of up to ${s.target} questions`
  return `${concepts} · ${qs}${s.seen ? ` · ${s.seen} answered` : ""}`
}

function SubRow({ label, meta, active, onClick }: { label: string; meta: string; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 rounded-md px-3 py-2 text-left text-sm",
        active ? "bg-accent text-foreground" : "text-muted-foreground hover:bg-accent/50 hover:text-foreground",
      )}
    >
      <span className="min-w-0 font-medium">{label}</span>
      <span className="text-xs">{meta}</span>
    </button>
  )
}

function QuestionSet({
  packKey,
  unit,
  sub,
  title,
  packHref,
  onNewSet,
}: {
  packKey: string
  unit: string
  sub: string
  title: string
  packHref: string
  onNewSet: () => void
}) {
  const [n, setN] = useState(0)
  const [right, setRight] = useState({ good: 0, done: 0 })
  const set = useApi(
    qk.packPractice(packKey, n, sub),
    (signal) => fetchPractice(packKey, SET, signal, sub || undefined, unit),
    { staleMs: Infinity },
  )
  return (
    <AsyncView
      q={set}
      errorTitle="Couldn't draw your review questions"
      isEmpty={(r) => r.questions.length === 0}
      empty={
        <EmptySheet>
          No practice questions for {title} yet.{" "}
          <Link className="underline" href={packHref}>
            Open the pack
          </Link>
        </EmptySheet>
      }
    >
      {(r) => {
        const repeats = Math.max(0, r.questions.length - r.unseen)
        return (
          <section className="flex flex-col gap-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-title font-medium">{title}</h2>
              <span className="text-meta text-muted-foreground">
                {r.unseen} of {r.pool} not answered yet
              </span>
            </div>
            {repeats > 0 && (
              <Note>
                {r.unseen === 0
                  ? `You've answered all ${r.pool} questions here, so this set repeats them.`
                  : `Only ${r.unseen} unanswered questions left here; the rest of this set are repeats.`}
              </Note>
            )}
            {r.questions.map((q) => (
              <QuestionCard
                key={`${n}:${q.itemKey}`}
                q={q}
                packKey={packKey}
                onAnswered={(ok) => setRight((x) => ({ good: x.good + (ok ? 1 : 0), done: x.done + 1 }))}
              />
            ))}
            <Sheet>
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="text-muted-foreground">
                  {right.done ? `${right.good} of ${right.done} right` : `${r.questions.length} questions`}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setRight({ good: 0, done: 0 })
                    setN(n + 1)
                    onNewSet()
                    window.scrollTo({ top: 0 })
                  }}
                >
                  New set
                </Button>
              </div>
            </Sheet>
          </section>
        )
      }}
    </AsyncView>
  )
}
