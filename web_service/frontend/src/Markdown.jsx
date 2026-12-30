import MarkdownRenderer from 'react-markdown'
import remarkGfm from 'remark-gfm'

// 결과물에 포함된 외부 이미지나 링크가 브라우저 요청을 만들지 않도록 텍스트만 표시한다.
const components = {
  img: ({ alt }) => <span>{alt}</span>,
  a: ({ children }) => <span>{children}</span>,
  h1: ({ children }) => <h3>{children}</h3>,
  h2: ({ children }) => <h4>{children}</h4>,
  table: ({ children }) => (
    <div className="table-wrap">
      <table>{children}</table>
    </div>
  ),
}

export function Markdown({ text }) {
  return (
    <div className="markdown-body">
      <MarkdownRenderer remarkPlugins={[remarkGfm]} components={components}>
        {text}
      </MarkdownRenderer>
    </div>
  )
}
