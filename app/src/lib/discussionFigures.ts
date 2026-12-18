const FIGURE_WORD =
  /\b(?:draw(?:ing|n)?|diagrams?|infographics?|figures?|charts?|sketch(?:es|ing)?|maps?|schematics?|sheets?|handouts?|one-pagers?)\b/i

/** Hint for the thinking indicator. The server decides whether to draw. */
export function draftAsksForFigure(draft: string): boolean {
  return FIGURE_WORD.test(draft)
}
