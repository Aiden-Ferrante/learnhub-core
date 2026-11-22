/** What the Calendar knows about one day, from the reads and the plan. Pure. */

import type { CalendarCourse } from "@/gateways/api/planner"
import type { CalendarData } from "@/surfaces/calendar/use-calendar"
import { dayLoad, type CalendarState, type DayLoad, type PlanItem } from "@/surfaces/calendar/calendar-model"

export type DayInfo = {
  date: string
  isToday: boolean
  isPast: boolean
  /** Reviews due that day (today: the overdue pile plus today's). */
  reviews: number
  reviewCourses: CalendarCourse[]
  plans: PlanItem[]
  load: DayLoad
  studiedMin: number
  sessions: number
  examIds: string[]
}

export function dayInfo(date: string, today: string, data: CalendarData, state: CalendarState): DayInfo {
  const isToday = date === today
  const isPast = date < today
  const day = isPast ? undefined : data.dueOn(date)
  const courses = new Map<string, CalendarCourse>()
  const merge = (cs: CalendarCourse[] | undefined) =>
    (cs ?? []).forEach((c) => {
      const cur = courses.get(c.doc)
      courses.set(c.doc, cur ? { ...cur, count: cur.count + c.count } : { ...c })
    })
  merge(day?.courses)
  if (isToday) merge(data.dueNow?.courses)
  const reviews = (day?.total ?? 0) + (isToday ? (data.dueNow?.total ?? 0) : 0)
  const plans = state.plans.filter((p) => p.date === date)
  const done = data.doneOn(date)
  return {
    date,
    isToday,
    isPast,
    reviews,
    reviewCourses: Array.from(courses.values()).sort((a, b) => b.count - a.count),
    plans,
    load: dayLoad(date, reviews, state.plans),
    studiedMin: Math.round(done?.minutes ?? 0),
    sessions: done?.sessions.length ?? 0,
    examIds: state.exams.filter((x) => x.date === date).map((x) => x.id),
  }
}
