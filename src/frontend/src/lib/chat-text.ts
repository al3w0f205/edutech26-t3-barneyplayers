export interface ChatBlock {
  kind: 'text' | 'ordered' | 'bulleted'
  lines: string[]
}

/** Render only text, emphasis and simple lists from an assistant response. */
export function chatBlocks(text: string): ChatBlock[] {
  const blocks: ChatBlock[] = []
  let current: ChatBlock | undefined
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim()
    if (!line) {
      if (current?.kind === 'text') current = undefined
      continue
    }
    if (/^(?:\d+[.)]|[-*•])$/.test(line)) continue
    const item = /^(\d+[.)]|[-*•])\s+(.+)$/.exec(line)
    const kind = item ? (/^\d/.test(item[1]) ? 'ordered' : 'bulleted') : 'text'
    if (!current || current.kind !== kind) {
      current = { kind, lines: [] }
      blocks.push(current)
    }
    current.lines.push(item?.[2] ?? line.replace(/^#{1,6}\s+/, ''))
  }
  return blocks
}

export function emphasis(text: string): string[] {
  return text.split(/\*\*([^*]+)\*\*/g)
}
