import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks';
import { Link } from 'react-router-dom';

function MarkdownLink({ href, children }) {
  if (href?.startsWith('/')) return <Link to={href}>{children}</Link>;
  if (href?.startsWith('https://') || href?.startsWith('http://')) {
    return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
  }
  return children;
}

function MarkdownTable({ children }) {
  return (
    <div className="assistant-message-table-scroll">
      <table>{children}</table>
    </div>
  );
}

export default function MessageContent({ content }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm, remarkBreaks]}
      components={{ a: MarkdownLink, table: MarkdownTable }}
    >
      {String(content || '')}
    </ReactMarkdown>
  );
}
