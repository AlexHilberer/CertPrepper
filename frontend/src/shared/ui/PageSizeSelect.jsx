/** A select over the offered page sizes; `onChange` gets the size as a number. */
export default function PageSizeSelect({ sizes, value, onChange, ...props }) {
  return (
    <select value={value} onChange={event => onChange(Number(event.target.value))} {...props}>
      {sizes.map(size => (
        <option key={size} value={size}>
          {size}
        </option>
      ))}
    </select>
  );
}
