import { describe, expect, it } from 'vitest'
import { chatBlocks, emphasis } from './chat-text'

describe('assistant message formatting', () => {
  it('groups numbered rows and discards an empty trailing list item', () => {
    expect(chatBlocks('Familias a contactar\r\n\r\n1. **REP-001**\r\n2. **REP-002**\r\n3.')).toEqual([
      { kind: 'text', lines: ['Familias a contactar'] },
      { kind: 'ordered', lines: ['**REP-001**', '**REP-002**'] },
    ])
  })

  it('gives each amount its own bullet and preserves inline emphasis', () => {
    const blocks = chatBlocks('Estimación\n\n- **Total:** USD 200,00\n- **Pendiente:** USD 10,00\n\nPuede cambiar.')
    expect(blocks.map((block) => block.kind)).toEqual(['text', 'bulleted', 'text'])
    expect(emphasis(blocks[1].lines[0])).toEqual(['', 'Total:', ' USD 200,00'])
  })
})
