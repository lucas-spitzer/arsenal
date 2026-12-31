import './Loader.css'

interface LoaderProps {
  label: string
  size?: 'sm' | 'lg'
}

function Cartridge({ x }: { x: number }) {
  return (
    <g className="arsenal-loader__cartridge">
      <path d={`M ${x - 4.5} 37 Q ${x - 4} 29 ${x} 23 Q ${x + 4} 29 ${x + 4.5} 37 Z`} />
      <path d={`M ${x - 5} 38 H ${x + 5} V 67 H ${x - 5} Z`} />
      <path d={`M ${x - 6} 67 H ${x + 6} V 72 H ${x - 6} Z`} />
    </g>
  )
}

export function Loader({ label, size = 'lg' }: LoaderProps) {
  return (
    <div className={`arsenal-loader arsenal-loader--${size}`} role="status" aria-live="polite">
      <span className="arsenal-loader__mark" aria-hidden="true">
        <svg viewBox="25 18 50 60" focusable="false">
          <Cartridge x={35} />
          <Cartridge x={50} />
          <Cartridge x={65} />
        </svg>
      </span>
      <span className="arsenal-loader__label">{label}</span>
    </div>
  )
}
