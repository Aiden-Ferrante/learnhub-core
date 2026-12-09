"use client"

/** One chapter's practice pack (stopgap until real chapter exams, Backlog "Real chapter
 *  exams"): the chapter exam opens its Exam tab and the chapter Review draws its practice
 *  MCQs (human, 2026-12-08). Found by title; built on first use. Claude writes it. */

import { createPack, fetchPacks, fetchPresets } from "@/gateways/api/packs"
import type { LearnTreeNode } from "@/gateways/api/outline"
import { qk, roots, useApi, useApiMutation } from "@/kit/data"
import { plainTitle } from "@/surfaces/library/chapter-cards"

export const chapterPackTitle = (chapter: LearnTreeNode) => `${plainTitle(chapter)} · chapter exam`

export function useChapterPack(docId: string | null | undefined, chapter: LearnTreeNode | undefined) {
  const title = chapter ? chapterPackTitle(chapter) : ""
  const list = useApi(qk.packs(docId ?? ""), (signal) => fetchPacks(docId as string, signal), {
    enabled: Boolean(docId),
    poll: (d) => (d?.packs.some((p) => p.title === title && p.status === "building") ? 10000 : false),
  })
  const found = list.data?.packs.find((p) => p.title === title && p.status !== "failed")

  const ensure = useApiMutation(
    async () => {
      if (!docId || !chapter?.sectionKey) throw new Error("This course has no document to build from.")
      const { packs } = await fetchPacks(docId)
      const have = packs.find((p) => p.title === title && p.status !== "failed")
      if (have) return have.key
      const { default: format } = await fetchPresets(docId)
      const { key } = await createPack({
        doc: docId,
        title,
        chapters: [{ scope: chapter.sectionKey, title: plainTitle(chapter) }],
        format,
        scopeNotes: "",
        examDate: null,
      })
      return key
    },
    { invalidates: [roots.packs] },
  )
  return { pack: found, loading: list.status === "loading", ensure }
}
