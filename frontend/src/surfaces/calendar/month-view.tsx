"use client"

/** Board 1 · Month: each day shows its review load against your daily budget, what you planned,
 *  and (past days) what you studied. Pick a day for the panel beside the grid. */

import { cn } from "@/kit/lib/utils"
import { DayPanel } from "@/surfaces/calendar/day-panel"
import { Meter } from "@/surfaces/calendar/calendar-ui"
import { dayInfo } from "@/surfaces/calendar/day-info"
import { monthWeeks, parse, sameMonth } from "@/surfaces/calendar/calendar-model"
import type { CalendarData, CalendarPlanApi } from "@/surfaces/calendar/use-calendar"

const HEADS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

export function MonthView({
  anchor,
  selected,
  today,
  data,
  plan,
  onSelect,
  dayHref,
}: {
  anchor: string
  selected: string
  today: string
  data: CalendarData
  plan: CalendarPlanApi
  onSelect: (d: string) => void
  dayHref: (d: string) => string
}) {
  const weeks = monthWeeks(anchor)
  const s = plan.state
  return (
    <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
      <div className="min-w-0">
        <div className="mb-1.5 grid grid-cols-7 gap-1 sm:gap-1.5">
          {HEADS.map((h) => (
            <span key={h} className="pl-1 text-micro uppercase tracking-label text-muted-foreground">
              <span className="sm:hidden">{h[0]}</span>
              <span className="hidden sm:inline">{h}</span>
            </span>
          ))}
        </div>
        <div className="flex flex-col gap-1 sm:gap-1.5">
          {weeks.map((w) => (
            <div key={w[0]} className="grid grid-cols-7 gap-1 sm:gap-1.5">
              {w.map((d) => {
                const info = dayInfo(d, today, data, s)
                const inMonth = sameMonth(d, anchor)
                const exam = info.examIds.length > 0
                return (
                  <button
                    key={d}
                    type="button"
                    onClick={() => onSelect(d)}
                    aria-pressed={d === selected}
                    aria-label={`${parse(d).toDateString()}: ${info.isPast ? `${info.sessions} sessions` : `${info.reviews} reviews, ${info.plans.length} planned`}`}
                    className={cn(
                      "flex min-h-[64px] flex-col gap-1 overflow-hidden rounded-lg border p-1 text-left transition-colors sm:min-h-[108px] sm:p-2",
                      inMonth ? "border-border bg-card" : "border-transparent bg-card/40 opacity-50",
                      info.isToday && "border-brand/70",
                      d === selected && "ring-2 ring-foreground/70",
                      "hover:border-foreground/30",
                    )}
                  >
                    <span className="flex items-center justify-between gap-1">
                      <span
                        className={cn(
                          "text-micro font-semibold tabular-nums",
                          info.isToday ? "rounded-full bg-brand px-1.5 text-primary-foreground" : info.isPast ? "text-muted-foreground" : "text-foreground",
                        )}
                      >
                        {parse(d).getDate()}
                      </span>
                      {exam && <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-status-fading" title="Exam" />}
                    </span>
                    {exam && <span className="hidden truncate text-micro font-medium text-status-fading sm:block">Exam</span>}
                    {!info.isPast && info.reviews > 0 && (
                      <span className={cn("truncate text-micro", info.isToday ? "text-status-due" : "text-foreground/80")}>
                        {info.reviews}
                        <span className="hidden sm:inline"> review{info.reviews === 1 ? "" : "s"}</span>
                      </span>
                    )}
                    {!info.isPast && info.load.minutes > 0 && <Meter minutes={info.load.minutes} budget={s.budgetMin} />}
                    <span className="hidden flex-col gap-0.5 sm:flex">
                      {info.plans.slice(0, 2).map((p) => (
                        <span key={p.id} className={cn("truncate border-l-2 pl-1.5 text-micro text-muted-foreground", p.done && "line-through")} style={{ borderColor: p.kind === "read" ? "hsl(var(--brand))" : "hsl(var(--status-mastered))" }}>
                          {p.label}
                        </span>
                      ))}
                      {info.plans.length > 2 && <span className="text-micro text-muted-foreground">+{info.plans.length - 2} more</span>}
                    </span>
                    {info.plans.length > 0 && <span className="text-micro text-muted-foreground sm:hidden">{info.plans.length} planned</span>}
                    {info.isPast && info.sessions > 0 && (
                      <span className="mt-auto truncate text-micro text-status-mastered">
                        ✓<span className="hidden sm:inline"> {info.studiedMin ? `${info.studiedMin}m` : "studied"}</span>
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          ))}
        </div>
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-micro text-muted-foreground">
          <span>Bar = the day&apos;s minutes against your {s.budgetMin}-minute budget</span>
          <span><span className="text-status-mastered">✓</span> studied</span>
          <span><span className="text-status-fading">●</span> exam</span>
        </p>
      </div>
      <DayPanel info={dayInfo(selected, today, data, s)} data={data} plan={plan} dayHref={dayHref(selected)} />
    </div>
  )
}
