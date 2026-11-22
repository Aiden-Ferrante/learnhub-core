"use client"

import { Suspense } from "react"
import { StudyPage } from "@/kit/study"
import { CalendarPage } from "@/surfaces/calendar"

export default function CalendarRoute() {
  return (
    <StudyPage wide>
      <Suspense fallback={null}>
        <CalendarPage />
      </Suspense>
    </StudyPage>
  )
}
