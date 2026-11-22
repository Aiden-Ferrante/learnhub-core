"use client"

import { useEffect } from "react"
import { useRouter } from "next/navigation"

/** /study was the Plan page; it is the Calendar since v0.33.0. */
export default function StudyRedirect() {
  const router = useRouter()
  useEffect(() => router.replace("/calendar"), [router])
  return null
}
