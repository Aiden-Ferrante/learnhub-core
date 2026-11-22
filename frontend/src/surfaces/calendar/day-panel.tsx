"use client"

/** The selected day, beside the month: its load against the budget, the reviews due by
 *  course, what is planned, new concepts against the cap, exam countdowns. */

import Link from "next/link"
import { Plus } from "lucide-react"
import { Button } from "@/kit/ui/button"
import { cleanCourseTitle } from "@/kit/lib/course-title"
import { AddPlanDialog, CourseDot, ExamChips, Meter, PlanRow } from "@/surfaces/calendar/calendar-ui"
import { label, movePlan, removeExam, removePlan, togglePlan, addPlan, type CalendarState } from "@/surfaces/calendar/calendar-model"
import type { DayInfo } from "@/surfaces/calendar/day-info"
import type { CalendarData, CalendarPlanApi } from "@/surfaces/calendar/use-calendar"
import { useState } from "react"

export function DayPanel({ info, data, plan, dayHref }: { info: DayInfo; data: CalendarData; plan: CalendarPlanApi; dayHref: string }) {
  const s: CalendarState = plan.state
  const [adding, setAdding] = useState<string | null>(null)
  const newCount = info.load.newCount
  return (
    <aside className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-5">
      <div>
        <p className="text-micro uppercase tracking-label text-muted-foreground">{info.isToday ? "Today" : label(info.date, { weekday: "long" })}</p>
        <p className="font-serif text-[1.4rem] font-semibold leading-tight">{label(info.date, { month: "long", day: "numeric" })}</p>
        {info.isPast ? (
          <p className="mt-1 text-meta text-muted-foreground">
            {info.sessions ? `Studied: ${info.sessions} session${info.sessions === 1 ? "" : "s"}${info.studiedMin ? ` · ${info.studiedMin} min` : ""}` : "Nothing studied."}
          </p>
        ) : (
          <>
            <p className="mt-1 text-meta text-muted-foreground">
              About {info.load.minutes} min planned · your budget is {s.budgetMin}
            </p>
            <Meter minutes={info.load.minutes} budget={s.budgetMin} className="mt-2 h-1.5" />
          </>
        )}
      </div>

      {!info.isPast && (
        <section className="flex flex-col gap-2">
          <p className="text-micro uppercase tracking-label text-muted-foreground">
            Reviews due · {info.reviews}
            {info.reviews ? ` · ~${Math.ceil(info.reviews * 1.2)} min` : ""}
          </p>
          {info.reviewCourses.length === 0 && <p className="text-meta text-muted-foreground">None.</p>}
          {info.reviewCourses.map((c) => {
            const course = data.courseOfDoc(c.doc)
            const title = course?.title ?? cleanCourseTitle(c.title).title
            return (
              <div key={c.doc} className="flex items-center gap-2 text-meta">
                <CourseDot title={title} />
                <span className="min-w-0 flex-1 truncate">{title}</span>
                <span className="shrink-0 text-micro text-muted-foreground">{c.count}</span>
                {info.isToday && course && (
                  <Link href={`/courses/${course.id}/review`} className="shrink-0 text-micro font-medium text-brand hover:underline">
                    Review
                  </Link>
                )}
              </div>
            )
          })}
        </section>
      )}

      <section className="flex flex-col gap-2 border-t border-border pt-3">
        <div className="flex items-center justify-between">
          <p className="text-micro uppercase tracking-label text-muted-foreground">Planned · {info.plans.length}</p>
          <button type="button" onClick={() => setAdding(info.date)} className="flex items-center gap-1 text-micro font-medium text-brand hover:underline">
            <Plus className="h-3 w-3" /> Plan
          </button>
        </div>
        {info.plans.length === 0 && <p className="text-meta text-muted-foreground">Nothing planned.</p>}
        {info.plans.map((p) => (
          <PlanRow
            key={p.id}
            p={p}
            course={data.byId.get(p.courseId)}
            onToggle={() => plan.update((x) => togglePlan(x, p.id))}
            onMove={(d) => plan.update((x) => movePlan(x, p.id, d))}
            onRemove={() => plan.update((x) => removePlan(x, p.id))}
          />
        ))}
        {!info.isPast && (
          <p className={newCount > s.newPerDay ? "text-micro text-status-due" : "text-micro text-muted-foreground"}>
            New concepts: about {newCount} of {s.newPerDay} a day
          </p>
        )}
      </section>

      {s.exams.length > 0 && (
        <section className="flex flex-col gap-2 border-t border-border pt-3">
          <p className="text-micro uppercase tracking-label text-muted-foreground">Countdown</p>
          <ExamChips state={s} byId={data.byId} onRemove={(id) => plan.update((x) => removeExam(x, id))} />
        </section>
      )}

      <Button asChild variant="outline" size="sm">
        <Link href={dayHref}>Open this day</Link>
      </Button>
      <AddPlanDialog
        date={adding}
        courses={data.courses}
        onClose={() => setAdding(null)}
        onAdd={(p) => {
          plan.update((x) => addPlan(x, p))
          setAdding(null)
        }}
      />
    </aside>
  )
}
