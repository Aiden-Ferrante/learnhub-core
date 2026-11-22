"use client"

/** /calendar (was Plan, /study; renamed 2026-11-21 from the "LearnHub — Calendar" canvas).
 *  One header, three views (Month opens by default), the view and day in the URL:
 *  `?view=month|week|day&date=YYYY-MM-DD`. */

import Link from "next/link"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"
import { ChevronLeft, ChevronRight, Plus } from "lucide-react"
import { Button } from "@/kit/ui/button"
import { ErrorNotice } from "@/kit/data"
import { cn } from "@/kit/lib/utils"
import { DayView } from "@/surfaces/calendar/day-view"
import { ExamChips } from "@/surfaces/calendar/calendar-ui"
import { MonthView } from "@/surfaces/calendar/month-view"
import { WeekView } from "@/surfaces/calendar/week-view"
import { addDays, label, parse, removeExam, todayIso, weekStart } from "@/surfaces/calendar/calendar-model"
import { useCalendarData, useCalendarPlan } from "@/surfaces/calendar/use-calendar"

type View = "month" | "week" | "day"
const VIEWS: { id: View; name: string }[] = [
  { id: "month", name: "Month" },
  { id: "week", name: "Week" },
  { id: "day", name: "Day" },
]

export function CalendarPage() {
  const params = useSearchParams()
  const router = useRouter()
  const pathname = usePathname()
  const today = todayIso()
  const view = (VIEWS.some((v) => v.id === params.get("view")) ? params.get("view") : "month") as View
  const date = /^\d{4}-\d{2}-\d{2}$/.test(params.get("date") ?? "") ? (params.get("date") as string) : today
  const [selected, setSelected] = useState<string | null>(null)
  const data = useCalendarData()
  const plan = useCalendarPlan()

  const href = (v: View, d: string) => `${pathname}?view=${v}&date=${d}`
  const go = (v: View, d: string) => router.replace(href(v, d))
  const step = (dir: 1 | -1) => {
    if (view === "day") return go(view, addDays(date, dir))
    if (view === "week") return go(view, addDays(date, 7 * dir))
    const d = parse(date)
    const m = new Date(d.getFullYear(), d.getMonth() + dir, 1)
    go(view, `${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, "0")}-01`)
  }
  const title =
    view === "month"
      ? label(date, { month: "long", year: "numeric" })
      : view === "week"
        ? `${label(weekStart(date), { month: "short", day: "numeric" })} – ${label(addDays(weekStart(date), 6), { month: "short", day: "numeric" })}`
        : label(date, { weekday: "long", month: "short", day: "numeric" })
  const pick = selected && selected.slice(0, 7) === date.slice(0, 7) ? selected : date.slice(0, 7) === today.slice(0, 7) ? today : date

  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div>
          <h1 className="font-serif text-[1.75rem] font-semibold leading-tight">Calendar</h1>
          <p className="text-meta text-muted-foreground">What&apos;s due, what you planned, what you did</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="icon" className="h-8 w-8" aria-label="Previous" onClick={() => step(-1)}>
            <ChevronLeft />
          </Button>
          <span className="min-w-[9.5rem] text-center text-meta font-semibold">{title}</span>
          <Button variant="outline" size="icon" className="h-8 w-8" aria-label="Next" onClick={() => step(1)}>
            <ChevronRight />
          </Button>
          <Button variant="outline" size="sm" className="h-8" onClick={() => { setSelected(today); go(view, today) }}>
            Today
          </Button>
          <span role="group" aria-label="View" className="flex rounded-lg border border-border p-0.5">
            {VIEWS.map((v) => (
              <Link
                key={v.id}
                href={href(v.id, view === "month" && v.id !== "month" ? pick : date)}
                replace
                aria-current={v.id === view ? "page" : undefined}
                className={cn("rounded-md px-3 py-1 text-micro", v.id === view ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:text-foreground")}
              >
                {v.name}
              </Link>
            ))}
          </span>
          <Button asChild size="sm" className="h-8">
            <Link href="/calendar/exam">
              <Plus />
              Exam date
            </Link>
          </Button>
        </div>
      </header>

      <ExamChips state={plan.state} byId={data.byId} onRemove={(id) => plan.update((x) => removeExam(x, id))} />
      {plan.saveError && <ErrorNotice compact title="Calendar not saved" error={plan.saveError} onRetry={plan.retry} />}
      {data.calendar.error && <ErrorNotice compact title="Couldn't load what is due" error={data.calendar.error} onRetry={data.calendar.retry} />}

      {view === "month" && (
        <MonthView anchor={date} selected={pick} today={today} data={data} plan={plan} onSelect={setSelected} dayHref={(d) => href("day", d)} />
      )}
      {view === "week" && <WeekView anchor={date} today={today} data={data} plan={plan} dayHref={(d) => href("day", d)} />}
      {view === "day" && <DayView anchor={date} today={today} data={data} plan={plan} dayHref={(d) => href("day", d)} />}
    </div>
  )
}
