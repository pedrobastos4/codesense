import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

/** Imagens ficam de fora: uma resposta da IA não pode disparar requisições externas. */
export const Markdown = ({ children }: { children: string }) => (
  <div className="prose-chat text-[15px] leading-relaxed break-words">
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      disallowedElements={['img']}
      components={{
        a: ({ href, children }) => (
          <a href={href} target="_blank" rel="noopener noreferrer nofollow">
            {children}
          </a>
        ),
      }}
    >
      {children}
    </ReactMarkdown>
  </div>
)
