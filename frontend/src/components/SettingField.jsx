export const SettingField = ({ label, value, unit, step = 1, onSave }) => (
  <div className="field"><span>{label}</span><span><input type="number" step={step} key={value} defaultValue={value} aria-label={label} onBlur={(e) => e.target.value !== '' && +e.target.value !== value && onSave(+e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.target.blur()} /> {unit}</span></div>
);
