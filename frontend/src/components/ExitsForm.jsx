const EXITS = [['stop', 'Stop loss: sell if the price falls to', 'c'], ['take', 'Auto-sell: sell when it reaches', 'c'], ['trail', 'Trailing stop: sell if it drops from its best by', 'c'], ['timed', 'Timed exit: sell this long before the close', 's']];

export function ExitsForm({ value, onSave }) {
  const set = (k, i, v) => onSave({ ...value, [k]: value[k].map((x, j) => (j === i ? v : x)) });
  return EXITS.map(([k, text, unit]) => (
    <div className="field" key={k}><label><input type="checkbox" checked={value[k][0]} onChange={(e) => set(k, 0, e.target.checked)} /> {text}</label>
      <span><input type="number" min="1" max="99" aria-label={text} key={value[k][1]} defaultValue={value[k][1]} onBlur={(e) => +e.target.value !== value[k][1] && e.target.value && set(k, 1, +e.target.value)} /> {unit}</span></div>
  ));
}
