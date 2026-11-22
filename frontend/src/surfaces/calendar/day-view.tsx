"use client"

/** Board 3 · Day: the day's plan in order (reviews due first, then planned reading and new
 *  concepts), each with Start; beside it what you studied, tomorrow, this week, the activity
 *  heatmap and your sessions (Log time). */

import Link from "next/link"
import { useMemo, useState } from "react"
import { Check, Plus } from "lucide-react"
import { Button } from "@/kit/ui/button"
import { cn } from "@/kit/lib/utils"
import { cleanCourseTitle } from "@/kit/lib/course-title"
import type { WorkingSession } from "@/gateways/api/planner"
import { StudyHeatmap } from "@/surfaces/library"
import { ManualSessionDialog, SessionsSheet } from "@/surfaces/studying"
import { AddPlanDialog, CourseDot, Meter, planHref } from "@/surfaces/calendar/calendar-ui"
import { dayInfo } from "@/surfaces/calendar/day-info"
import { addDays, addPlan, label, NEW_MIN, removePlan, REVIEW_MIN, togglePlan, weekStart } from "@/surfaces/calendar/calendar-model"
import type { CalendarData, CalendarPlanApi } from "@/surfaces/calendar/use-calendar"

export function DayView({ anchor, today, data, plan, dayHref }: { anchor: string; today: string; data: CalendarData; plan: CalendarPlanApi; dayHref: (d: string) => string }) {
  const s = plan.state
  const info = dayInfo(anchor, today, data, s)
  const tomorrow = dayInfo(addDays(anchor, 1), today, data, s)
  const week = Array.from({ length: 7 }, (_, i) => addDays(weekStart(anchor), i))
  const [adding, setAdding] = useState<string | null>(null)
  const [manualOpen, setManualOpen] = useState(false)
  const [editing, setEditing] = useState<WorkingSession | null>(null)
  const manualCourses = useMemo(() => data.courses.filter((c) => c.learnDocId).map((c) => ({ doc: c.learnDocId as string, title: c.title })), [data.courses])
  const did = data.doneOn(anchor)?.sessions ?? []
  const doneMin = info.studiedMin

  return (
    <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
      <section className="flex min-w-0 flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-body font-semibold">{info.isToday ? "Today's plan" : info.isPast ? "What was planned" : "Plan for the day"}</h2>
          {!info.isPast && (
            <span className="text-micro tabular-nums text-muted-foreground">
              About {info.load.minutes} min · budget {s.budgetMin}
              {info.isToday && doneMin > 0 ? ` · ${doneMin} min studied so far` : ""}
            </span>
          )}
        </div>
        {!info.isPast && <Meter minutes={info.load.minutes} budget={s.budgetMin} className="h-1.5" />}

        {!info.isPast &&
          info.reviewCourses.map((c, i) => {
            const course = data.courseOfDoc(c.doc)
            const title = course?.title ?? cleanCourseTitle(c.title).title
            return (
              <Step key={c.doc} n={i + 1} title={`Review ${c.count} due`} sub={<><CourseDot title={title} /> <span className="truncate">{title}</span> · ~{Math.ceil(c.count * REVIEW_MIN)} min</>}>
                {course && info.isToday && (
                  <Button asChild size="sm">
                    <Link href={`/courses/${course.id}/review`}>Start</Link>
                  </Button>
                )}
              </Step>
            )
          })}
        {info.plans.map((p, i) => {
          const course = data.byId.get(p.courseId)
          return (
            <Step
              key={p.id}
              n={info.reviewCourses.length * (info.isPast ? 0 : 1) + i + 1}
              done={p.done}
              title={p.label}
              sub={<>{course && <CourseDot title={course.title} />} <span className="truncate">{course?.title ?? "Course removed"}</span> · {p.minutes} min{p.kind === "new" ? ` · ~${Math.round(p.minutes / NEW_MIN)} concepts` : ""}</>}
            >
              <Button variant="ghost" size="sm" onClick={() => plan.update((x) => togglePlan(x, p.id))}>{p.done ? "Undo" : "Done"}</Button>
              {!p.done && (
                <Button asChild size="sm" variant="outline">
                  <Link href={planHref(p)}>Start</Link>
                </Button>
              )}
              <Button variant="ghost" size="sm" aria-label={`Remove "${p.label}"`} onClick={() => plan.update((x) => removePlan(x, p.id))}>×</Button>
            </Step>
          )
        })}
        {!info.isPast && info.reviewCourses.length === 0 && info.plans.length === 0 && <p className="text-meta text-muted-foreground">Nothing due and nothing planned.</p>}
        {!info.isPast && (
          <button type="button" onClick={() => setAdding(anchor)} className="flex items-center justify-center gap-1 rounded-xl border border-dashed border-border py-2.5 text-meta text-muted-foreground hover:border-foreground/30 hover:text-foreground">
            <Plus className="h-4 w-4" /> Plan reading or new concepts
          </button>
        )}
      </section>

      <aside className="flex min-w-0 flex-col gap-4">
        <div className="flex flex-col gap-2 rounded-2xl border border-border bg-card p-4">
          <p className="text-micro uppercase tracking-label text-muted-foreground">{info.isToday ? "What you did today" : "What you did"}</p>
          {did.length === 0 && <p className="text-meta text-muted-foreground">Nothing recorded{info.isPast || info.isToday ? "" : " yet"}.</p>}
          {did.map((x) => (
            <div key={`${x.start}`} className="flex gap-2 text-meta">
              <span className="h-fit rounded bg-muted px-1.5 py-0.5 text-[0.65rem] uppercase tracking-label text-muted-foreground">{x.kind}</span>
              <span className="min-w-0">
                <span className="block truncate">{x.courses.map((c) => data.courseOfDoc(c.doc)?.title ?? cleanCourseTitle(c.title).title).join(", ")}</span>
                <span className="text-micro text-muted-foreground">
                  {new Date(x.start * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}
                  {x.durationMin >= 1 ? ` · ${Math.round(x.durationMin)} min` : " · brief"}
                </span>
              </span>
            </div>
          ))}
        </div>
        {!info.isPast && (
          <Link href={dayHref(tomorrow.date)} className="flex flex-col gap-1 rounded-2xl border border-border bg-card p-4 hover:border-foreground/30">
            <span className="text-micro uppercase tracking-label text-muted-foreground">Next · {label(tomorrow.date, { weekday: "short", month: "short", day: "numeric" })}</span>
            <span className="text-meta">{tomorrow.reviews} reviews · {tomorrow.plans.length} planned · ~{tomorrow.load.minutes} min</span>
          </Link>
        )}
        <div className="flex flex-col gap-2 rounded-2xl border border-border bg-card p-4">
          <p className="text-micro uppercase tracking-label text-muted-foreground">This week</p>
          <div className="flex gap-1.5">
            {week.map((d) => {
              const studied = (data.doneOn(d)?.sessions.length ?? 0) > 0
              const future = d > today
              return (
                <Link key={d} href={dayHref(d)} title={label(d, { weekday: "long", month: "short", day: "numeric" })} className={cn("grid h-8 w-8 place-items-center rounded-lg text-micro", studied ? "bg-status-mastered/20 text-status-mastered" : future ? "border border-dashed border-border text-muted-foreground" : "bg-muted text-muted-foreground", d === anchor && "ring-1 ring-foreground/60")}>
                  {studied ? <Check className="h-3.5 w-3.5" /> : label(d, { weekday: "narrow" })}
                </Link>
              )
            })}
          </div>
        </div>
        <StudyHeatmap />
        <SessionsSheet q={data.sessions} onLog={() => { setEditing(null); setManualOpen(true) }} onEdit={(x) => { setEditing(x); setManualOpen(true) }} />
      </aside>

      <AddPlanDialog date={adding} courses={data.courses} onClose={() => setAdding(null)} onAdd={(p) => { plan.update((x) => addPlan(x, p)); setAdding(null) }} />
      <ManualSessionDialog open={manualOpen} editing={editing} courses={manualCourses} onClose={() => setManualOpen(false)} />
    </div>
  )
}

function Step({ n, title, sub, done, children }: { n: number; title: string; sub: React.ReactNode; done?: boolean; children?: React.ReactNode }) {
  return (
    <div className={cn("flex flex-wrap items-center gap-3 rounded-xl border border-border bg-card px-4 py-3", done && "opacity-60")}>
      <span className={cn("grid h-7 w-7 shrink-0 place-items-center rounded-full text-micro font-semibold", done ? "bg-status-mastered/25 text-status-mastered" : "border border-border text-muted-foreground")}>
        {done ? <Check className="h-3.5 w-3.5" /> : n}
      </span>
      <div className="min-w-0 flex-1">
        <p className={cn("font-medium leading-snug", done && "line-through")}>{title}</p>
        <p className="flex min-w-0 items-center gap-1.5 text-micro text-muted-foreground">{sub}</p>
      </div>
      <div className="flex shrink-0 items-center gap-1">{children}</div>
    </div>
  )
}
