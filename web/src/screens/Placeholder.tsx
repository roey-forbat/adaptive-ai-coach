import { Card } from '../components/ui'

export default function Placeholder({ title, text }: { title: string; text: string }) {
  return (
    <div className="pt-4">
      <h1 className="font-display text-[1.75rem] leading-tight">{title}</h1>
      <Card className="mt-4">
        <p className="text-muted">{text}</p>
        <p className="mt-2 text-muted">Until then, everything is still in the current dashboard.</p>
      </Card>
    </div>
  )
}
