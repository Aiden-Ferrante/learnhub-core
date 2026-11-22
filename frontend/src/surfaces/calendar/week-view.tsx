"use client"

/** Board 2 · Week: seven days against your daily budget, with the two settings that shape a
 *  day: the time budget and how many new concepts a day. Reviews come from the scheduler and
 *  only move by being done early; planned work moves with its date field. */

import Link from "next/link"
import { useState } from "react"
import { Plus } from "lucide-react"
import { Label } from "@/kit/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/kit/ui/select"
import { cn } from "@/kit/lib/utils"
import { AddPlanDialog, Meter, PlanRow } from "@/surfaces/calendar/calendar-ui"
import { dayInfo } from "@/surfaces/calendar/day-info"
import { addDays, addPlan, label, movePlan, removePlan, setBudget, togglePlan, weekStart } from "@/surfaces/calendar/calendar-model"
import type { CalendarData, CalendarPlanApi } from "@/surfaces/calendar/use-calendar"

const BUDGETS = [15, 30, 45, 60, 90, 120]
const CAPS = [5, 10, 15, 20, 30, 50]

export function WeekView({ anchor, today, data, plan, dayHref }: { anchor: string; today: string; data: CalendarData; plan: CalendarPlanApi; dayHref: (d: string) => string }) {
  const s = plan.state
  const [adding, setAdding] = useState<string | null>(null)
  const days = Array.from({ length: 7 }, (_, i) => dayInfo(addDays(weekStart(anchor), i), today, data, s))
  const upcoming = days.filter((d) => !d.isPast)
  const totals = {
    reviews: upcoming.reduce((n, d) => n + d.reviews, 0),
    reading: upcoming.reduce((n, d) => n + d.plans.filter((p) => p.kind === "read").length, 0),
    newCount: upcoming.reduce((n, d) => n + d.load.newCount, 0),
    minutes: upcoming.reduce((n, d) => n + d.load.minutes, 0),
  }
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-xl border border-border bg-card px-4 py-3 text-meta">
        <span><b className="tabular-nums">{totals.reviews}</b> <span className="text-muted-foreground">review{totals.reviews === 1 ? "" : "s"}</span></span>
        <span><b className="tabular-nums">{totals.reading}</b> <span className="text-muted-foreground">reading session{totals.reading === 1 ? "" : "s"}</span></span>
        <span><b className="tabular-nums">{totals.newCount}</b> <span className="text-muted-foreground">new concepts</span></span>
        <span><b className="tabular-nums">{Math.floor(totals.minutes / 60) ? `${Math.floor(totals.minutes / 60)}h ` : ""}{totals.minutes % 60}m</b> <span className="text-muted-foreground">planned</span></span>
        <span className="ml-auto flex flex-wrap items-center gap-3">
          <Setting id="budget" label="Daily budget" value={s.budgetMin} options={BUDGETS} suffix=" min" onChange={(v) => plan.update((x) => setBudget(x, v, x.newPerDay))} />
          <Setting id="cap" label="New concepts a day" value={s.newPerDay} options={CAPS} onChange={(v) => plan.update((x) => setBudget(x, x.budgetMin, v))} />
        </span>
      </div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
        {days.map((d) => (
          <div key={d.date} className={cn("flex min-h-[180px] flex-col gap-2 rounded-xl border bg-card p-3", d.isToday ? "border-brand/70" : "border-border", d.isPast && "opacity-70")}>
            <Link href={dayHref(d.date)} className="flex items-baseline justify-between hover:underline">
              <span className="text-meta font-semibold">{label(d.date, { weekday: "short", day: "numeric" })}</span>
              {d.isToday && <span className="text-micro text-brand">today</span>}
            </Link>
            {d.isPast ? (
              <p className="text-micro text-muted-foreground">{d.sessions ? `✓ ${d.sessions} session${d.sessions === 1 ? "" : "s"}${d.studiedMin ? ` · ${d.studiedMin} min` : ""}` : "Nothing studied"}</p>
            ) : (
              <>
                <p className="text-micro tabular-nums text-muted-foreground">
                  {d.load.minutes} of {s.budgetMin} min
                </p>
                <Meter minutes={d.load.minutes} budget={s.budgetMin} />
                {d.reviews > 0 && (
                  <div className="rounded-lg border border-border bg-background/40 px-2.5 py-2">
                    <p className="text-meta font-medium">{d.reviews} review{d.reviews === 1 ? "" : "s"}</p>
                    <p className="text-micro text-muted-foreground">~{Math.ceil(d.reviews * 1.2)} min · from the scheduler</p>
                  </div>
                )}
              </>
            )}
            {d.plans.map((p) => (
              <PlanRow
                key={p.id}
                p={p}
                course={data.byId.get(p.courseId)}
                onToggle={() => plan.update((x) => togglePlan(x, p.id))}
                onMove={(day) => plan.update((x) => movePlan(x, p.id, day))}
                onRemove={() => plan.update((x) => removePlan(x, p.id))}
                compact
              />
            ))}
            {!d.isPast && (
              <button type="button" onClick={() => setAdding(d.date)} className="mt-auto flex items-center justify-center gap-1 rounded-lg border border-dashed border-border py-1.5 text-micro text-muted-foreground hover:border-foreground/30 hover:text-foreground">
                <Plus className="h-3 w-3" /> Plan
              </button>
            )}
          </div>
        ))}
      </div>
      <p className="text-micro text-muted-foreground">Reviews come from the scheduler: you can do them early, not move them. Reading and new concepts are yours to plan and move.</p>
      <AddPlanDialog
        date={adding}
        courses={data.courses}
        onClose={() => setAdding(null)}
        onAdd={(p) => {
          plan.update((x) => addPlan(x, p))
          setAdding(null)
        }}
      />
    </div>
  )
}

function Setting({ id, label: text, value, options, suffix = "", onChange }: { id: string; label: string; value: number; options: number[]; suffix?: string; onChange: (v: number) => void }) {
  const opts = options.includes(value) ? options : [...options, value].sort((a, b) => a - b)
  return (
    <span className="flex items-center gap-2">
      <Label htmlFor={id} className="text-micro font-normal text-muted-foreground">{text}</Label>
      <Select value={String(value)} onValueChange={(v) => onChange(Number(v))}>
        <SelectTrigger id={id} className="h-8 w-[92px]"><SelectValue /></SelectTrigger>
        <SelectContent>{opts.map((o) => <SelectItem key={o} value={String(o)}>{o}{suffix}</SelectItem>)}</SelectContent>
      </Select>
    </span>
  )
}
