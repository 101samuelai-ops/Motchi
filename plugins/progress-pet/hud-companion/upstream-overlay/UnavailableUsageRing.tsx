/** No provider quota is different from zero usage. Keep that state visible. */
export function UnavailableUsageRing({size, width, light}: {size:number; width:number; light:boolean}) {
  return <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}
    role="img" aria-label="Usage unavailable: this connection supplies no quota or credit limit"
    style={{position:"absolute",inset:0,pointerEvents:"none"}}>
    <title>Usage unavailable · no quota or credit limit supplied</title>
    <circle cx={size/2} cy={size/2} r={(size-width)/2} fill="none"
      stroke={light?"#6b7280":"#9ca3af"} strokeWidth={width} strokeDasharray="2 3" opacity=".65"/>
  </svg>;
}
