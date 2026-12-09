"use client"

/** A chapter's Review (human, 2026-12-08: the definition-matching Review was far too easy;
 *  Review questions are Claude's): the chapter pack's practice MCQs — scenario questions
 *  that need the idea applied, never the exam's held-back pool. Each answer grades its skill,
 *  so the pack's spaced review schedules it. "New set" draws again. */

import Link from "next/link"
import { useState } from "react"
import { Button } from "@/kit/ui/button"
import { AsyncView, qk, useApi } from "@/kit/data"
import { Sheet } from "@/kit/study"
import { fetchPractice, type PackSummary } from "@/gateways/api/packs"
import { EmptySheet } from "@/surfaces/practicing/pack-shared"
import { QuestionCard } from "@/surfaces/practicing/question-card"

const SET = 15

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
  const [n, setN] = useState(0)
  const [right, setRight] = useState({ good: 0, done: 0 })
  const ready = pack?.status === "ready" || (pack != null && pack.ready > 0)
  const set = useApi(qk.packPractice(pack?.key ?? "", n), (signal) => fetchPractice(pack!.key, SET, signal), {
    enabled: Boolean(pack && ready),
    staleMs: Infinity,
  })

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
  return (
    <AsyncView
      q={set}
      errorTitle="Couldn't draw your review questions"
      isEmpty={(r) => r.questions.length === 0}
      empty={
        <EmptySheet>
          This chapter&apos;s pack has no practice questions yet.{" "}
          <Link className="underline" href={packHref(pack.key)}>
            Open the pack
          </Link>
        </EmptySheet>
      }
    >
      {(r) => (
        <section className="flex flex-col gap-3">
          {r.questions.map((q) => (
            <QuestionCard
              key={`${n}:${q.itemKey}`}
              q={q}
              packKey={pack.key}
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
                  window.scrollTo({ top: 0 })
                }}
              >
                New set
              </Button>
            </div>
          </Sheet>
        </section>
      )}
    </AsyncView>
  )
}
