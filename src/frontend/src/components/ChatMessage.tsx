import { motion, useReducedMotion } from 'motion/react'
import { Fragment } from 'react'
import { chatBlocks, emphasis } from '../lib/chat-text'

function strongParts(line: string) {
  return emphasis(line).map((part, index) =>
    index % 2 === 1 ? <strong key={index}>{part}</strong> : <Fragment key={index}>{part}</Fragment>,
  )
}

export function ChatMessage({ who, text }: { who: 'yo' | 'edumatch'; text: string }) {
  const reduced = useReducedMotion()
  return (
    <motion.div
      className={`chat-turn chat-${who}`}
      initial={reduced ? false : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: reduced ? 0 : 0.18 }}
    >
      <span className="sr-only">{who === 'yo' ? 'Tú: ' : 'EduMatch: '}</span>
      {who === 'yo' ? <p>{text}</p> : (
        <div className="chat-copy">
          {chatBlocks(text).map((block, index) => {
            if (block.kind === 'text') {
              return <p key={index}>{block.lines.map((line, lineIndex) => (
                <Fragment key={lineIndex}>{lineIndex > 0 && <br />}{strongParts(line)}</Fragment>
              ))}</p>
            }
            const List = block.kind === 'ordered' ? 'ol' : 'ul'
            return <List key={index}>{block.lines.map((line, lineIndex) => (
              <li key={lineIndex}>{strongParts(line)}</li>
            ))}</List>
          })}
        </div>
      )}
    </motion.div>
  )
}
