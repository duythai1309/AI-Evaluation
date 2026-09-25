export default function WordDiff({ alignment = [] }) {
  if (!alignment?.length) return <p className="voice-word-diff is-empty">Không có alignment.</p>;
  return (
    <div className="voice-word-diff" aria-label="Word-level transcript diff">
      {alignment.map((item, index) => {
        if (item.op === 'eq') return <span key={index} className="voice-diff-token is-eq">{item.ref}</span>;
        if (item.op === 'sub') return <span key={index} className="voice-diff-token is-sub"><del>{item.ref}</del><ins>{item.hyp}</ins></span>;
        if (item.op === 'del') return <del key={index} className="voice-diff-token is-del">{item.ref}</del>;
        if (item.op === 'ins') return <ins key={index} className="voice-diff-token is-ins">{item.hyp}</ins>;
        return null;
      })}
    </div>
  );
}
