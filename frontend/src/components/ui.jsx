export const Card = ({ title, sub, right, children, className = '' }) => (
  <section className={`card ${className}`}>
    {(title || right) && <div className="card-head"><h2>{title}{sub && <small>{sub}</small>}</h2>{right}</div>}
    {children}
  </section>
);

export const Seg = ({ value, onChange, options, label }) => (
  <div className="seg" role="group" aria-label={label}>
    {options.map(([k, name]) => <button key={k} aria-pressed={value === k} onClick={() => onChange(k)}>{name}</button>)}
  </div>
);

export const Toggle = ({ on, onChange, children, disabled }) => (
  <label className="toggle"><span>{children}</span><input type="checkbox" role="switch" checked={on} disabled={disabled} onChange={(e) => onChange(e.target.checked)} /><i /></label>
);

export const Stats = ({ items, big }) => (
  <dl className={`stats ${big ? 'big' : ''}`}>{items.map(([k, v, t, tip]) => <div key={k} title={tip}><dt>{k}</dt><dd className={t || ''}>{v}</dd></div>)}</dl>
);

// head: 'Name' or '>Name' for right-aligned numbers
export const Table = ({ head, rows, empty = 'Nothing yet.' }) => (rows.length ? (
  <div className="scroll-x"><table>
    <thead><tr>{head.map((h, i) => <th key={i} className={h[0] === '>' ? 'r' : ''}>{h.replace('>', '')}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={r.key ?? i}>{(r.cells ?? r).map((c, j) => <td key={j} className={head[j][0] === '>' ? 'r' : ''}>{c}</td>)}</tr>)}</tbody>
  </table></div>
) : <p className="mut">{empty}</p>);

export const Num = ({ v, children }) => <span className={v > 0 ? 'good' : v < 0 ? 'bad' : ''}>{children}</span>;
