"use client"

/** Board 4 · Plan to an exam (/calendar/exam): pick a course, a date, the chapters it covers and
 *  minutes a day; the plan spreads each unstudied chapter (read, then learn its concepts) over the
 *  days up to two days before the exam, warns when it is tight, and shows each chapter's
 *  readiness. "Put it on the calendar" saves the exam and its plan. */

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useMemo, useState } from "react"
import { Button } from "@/kit/ui/button"
import { Input } from "@/kit/ui/input"
import { Label } from "@/kit/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/kit/ui/select"
import { qk, useApi } from "@/kit/data"
import { cn } from "@/kit/lib/utils"
import { fetchMastery } from "@/gateways/api/progress"
import { useChapterList } from "@/surfaces/library"
import { addDays, addExam, daysBetween, label, planExam, REVIEW_MIN, todayIso, type ExamChapter } from "@/surfaces/calendar/calendar-model"
import { useCalendarData, useCalendarPlan } from "@/surfaces/calendar/use-calendar"

const MINUTES = [15, 20, 30, 40, 45, 60, 90]

export function ExamPlanner() {
  const router = useRouter()
  const data = useCalendarData()
  const plan = useCalendarPlan()
  const today = todayIso()
  const ready = useMemo(() => data.courses.filter((c) => c.status === "ready" && c.learnDocId), [data.courses])
  const [courseId, setCourseId] = useState("")
  const course = ready.find((c) => c.id === courseId) ?? ready[0]
  const [date, setDate] = useState(addDays(today, 21))
  const [minutes, setMinutes] = useState(30)
  const [unpicked, setUnpicked] = useState<Set<string>>(new Set())

  const { chapters } = useChapterList(course?.learnDocId, EMPTY)
  const mastery = useApi(qk.mastery(course?.learnDocId ?? ""), (signal) => fetchMastery(course?.learnDocId, signal), { enabled: !!course?.learnDocId })
  const chs: ExamChapter[] = chapters.map((c) => ({ key: c.key, title: c.title, label: c.label, studied: mastery.data?.bySection?.[c.key]?.coverage ?? 0 }))
  const picked = chs.filter((c) => !unpicked.has(c.key)).map((c) => c.key)
  const valid = !!course && date > today && picked.length > 0
  const exam = { courseId: course?.id ?? "", date, chapters: picked, minutesPerDay: minutes }
  const preview = valid ? planExam(exam, chs, addDays(today, 1), "preview") : null
  const days = valid ? Array.from({ length: daysBetween(today, date) }, (_, i) => addDays(today, i + 1)) : []

  return (
    <div className="flex flex-col gap-5">
      <header>
        <h1 className="font-serif text-[1.75rem] font-semibold leading-tight">Plan to an exam</h1>
        <p className="text-meta text-muted-foreground">Give a course an exam date and the calendar spreads the reading up to it.</p>
      </header>
      <div className="grid items-start gap-5 lg:grid-cols-[320px_minmax(0,1fr)]">
        <form
          className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-5"
          onSubmit={(e) => {
            e.preventDefault()
            if (!valid || !course) return
            plan.update((x) => addExam(x, exam, (id) => planExam(exam, chs, addDays(today, 1), id)))
            router.push("/calendar?view=month")
          }}
        >
          <div className="space-y-1.5">
            <Label>Course</Label>
            <Select value={course?.id ?? ""} onValueChange={(v) => { setCourseId(v); setUnpicked(new Set()) }}>
              <SelectTrigger><SelectValue placeholder="Pick a course" /></SelectTrigger>
              <SelectContent>{ready.map((c) => <SelectItem key={c.id} value={c.id}>{c.title}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="exam-date">Exam date</Label>
            <Input id="exam-date" type="date" min={addDays(today, 1)} value={date} onChange={(e) => setDate(e.target.value)} className="[color-scheme:dark]" />
          </div>
          <div className="space-y-1.5">
            <Label>Time a day for this course</Label>
            <Select value={String(minutes)} onValueChange={(v) => setMinutes(Number(v))}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>{MINUTES.map((m) => <SelectItem key={m} value={String(m)}>{m} min</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <p className="text-micro text-muted-foreground">
            Raising recall to 95 % before the exam is designed but not built yet: the scheduler keeps its 90 % target.
          </p>
          <Button type="submit" disabled={!valid || !plan.ready}>
            Put it on the calendar
          </Button>
          <Link href="/calendar" className="text-center text-micro text-muted-foreground hover:underline">Cancel</Link>
        </form>

        <section className="flex min-w-0 flex-col gap-4">
          {preview?.warning && <p className="rounded-xl border border-status-due/40 bg-status-due/10 px-4 py-3 text-meta">{preview.warning}</p>}
          {preview && !preview.warning && preview.lastRead && (
            <p className="rounded-xl border border-border bg-card px-4 py-3 text-meta">
              The last chapter is read on <b>{label(preview.lastRead, { weekday: "short", month: "short", day: "numeric" })}</b>, {preview.slack} days before the exam, so every chapter gets a few reviews.
            </p>
          )}
          {valid && (
            <div className="flex flex-col gap-2 rounded-2xl border border-border bg-card p-4">
              <p className="flex justify-between text-micro uppercase tracking-label text-muted-foreground">
                <span>Minutes a day · {label(addDays(today, 1), { month: "short", day: "numeric" })} → {label(date, { month: "short", day: "numeric" })}</span>
                <span className="normal-case tracking-normal"><span className="text-brand">■</span> reading + new · <span className="text-foreground/50">■</span> reviews already due</span>
              </p>
              <div className="flex h-28 items-end gap-0.5 overflow-x-auto">
                {days.map((d) => {
                  const mine = preview?.items.filter((p) => p.date === d) ?? []
                  const planned = mine.reduce((n, p) => n + p.minutes, 0)
                  const reviews = Math.ceil((data.dueOn(d)?.total ?? 0) * REVIEW_MIN)
                  const isExam = d === date
                  const scale = 1.6
                  return (
                    <span key={d} className="flex min-w-[10px] flex-1 flex-col justify-end gap-px" title={`${label(d, { weekday: "short", month: "short", day: "numeric" })}: ${planned} min planned, ${reviews} min reviews`}>
                      <span className="block rounded-sm bg-foreground/40" style={{ height: Math.min(100, reviews * scale) }} />
                      <span className={cn("block rounded-sm", isExam ? "bg-status-fading" : "bg-brand")} style={{ height: isExam ? 100 : Math.min(100, planned * scale) }} />
                    </span>
                  )
                })}
              </div>
            </div>
          )}
          <div className="flex flex-col gap-1 rounded-2xl border border-border bg-card p-4">
            <p className="mb-1 flex items-center justify-between text-micro uppercase tracking-label text-muted-foreground">
              <span>Chapters · {picked.length} of {chs.length}</span>
              <span className="normal-case tracking-normal">Studied ≥ 50 % counts as read</span>
            </p>
            {chs.length === 0 && <p className="text-meta text-muted-foreground">{course ? "Loading chapters…" : "Pick a course."}</p>}
            {chs.map((c) => {
              const on = !unpicked.has(c.key)
              const when = preview?.when[c.key]
              const pct = Math.round(c.studied * 100)
              return (
                <label key={c.key} className="grid cursor-pointer grid-cols-[18px_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 rounded-lg px-1 py-1.5 text-meta hover:bg-muted/40 sm:grid-cols-[18px_minmax(0,1fr)_110px_140px]">
                  <input
                    type="checkbox"
                    checked={on}
                    onChange={() => setUnpicked((u) => { const n = new Set(u); if (n.has(c.key)) n.delete(c.key); else n.add(c.key); return n })}
                    className="h-4 w-4 accent-[hsl(var(--brand))]"
                  />
                  <span className={cn("truncate", !on && "text-muted-foreground line-through")}>{c.label ? `${c.label} · ` : ""}{c.title}</span>
                  <span className="text-micro text-muted-foreground">{!on ? "not covered" : when === "read" ? "already studied" : when ? `read ${label(when, { month: "short", day: "numeric" })}` : "—"}</span>
                  <span className="col-span-3 flex items-center gap-2 sm:col-span-1">
                    <span className="h-1 flex-1 overflow-hidden rounded-full bg-muted"><span className={cn("block h-full rounded-full", pct >= 60 ? "bg-status-mastered" : "bg-status-due")} style={{ width: `${pct}%` }} /></span>
                    <span className="w-8 text-right text-micro tabular-nums text-muted-foreground">{pct}%</span>
                  </span>
                </label>
              )
            })}
          </div>
        </section>
      </div>
    </div>
  )
}
const EMPTY: never[] = []
