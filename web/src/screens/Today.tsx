export default function Today() { return <Placeholder title="Today" text="Your shop briefing will appear here." /> }
function Placeholder({ title, text }: { title: string; text: string }) { return <section className="placeholder"><span>COMING SOON</span><h2>{title}</h2><p>{text}</p></section> }
