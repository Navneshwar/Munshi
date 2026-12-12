import DataButtons from './DataButtons'
import type { ExportModule } from '../api'

type Card = { title: string; text: string; exports: { module: ExportModule; label: string }[]; importModule?: 'products' | 'customers' | 'suppliers'; importLabel?: string }

// One place for every file going in or out of Munshi. Each card says what the file holds.
const cards: Card[] = [
  { title: 'Items', text: 'Your item list with brand, unit, price, GST and reorder level. Add an opening_stock column to start with what is on the shelf.', exports: [{ module: 'products', label: 'items' }], importModule: 'products', importLabel: 'Upload item list' },
  { title: 'Customers', text: 'Customer names and phone numbers.', exports: [{ module: 'customers', label: 'customers' }], importModule: 'customers', importLabel: 'Upload customers' },
  { title: 'Suppliers', text: 'Supplier names and WhatsApp numbers.', exports: [{ module: 'suppliers', label: 'suppliers' }], importModule: 'suppliers', importLabel: 'Upload suppliers' },
  { title: 'Stock on hand', text: 'How many of each item are in the showcase and the godown right now.', exports: [{ module: 'inventory', label: 'stock' }] },
  { title: 'Stock lots', text: 'Each delivery received, with date, supplier and cost.', exports: [{ module: 'lots', label: 'stock lots' }] },
  { title: 'Sales bills', text: 'Every bill with date, customer and amount. Open it in Excel or send it to your accountant.', exports: [{ module: 'sales', label: 'sales bills' }] },
  { title: 'Purchases', text: 'Orders placed with suppliers and what was received.', exports: [{ module: 'purchases', label: 'purchases' }] },
  { title: 'Payments', text: 'Money received from customers and paid to suppliers.', exports: [{ module: 'payments', label: 'payments' }] },
  { title: 'Customer requests', text: 'Every “illa” and follow-up you recorded.', exports: [{ module: 'requests', label: 'requests' }] },
]

export default function ImportExport() {
  return <section className="data-section">
    <p className="settings-description">Get your data into or out of Munshi. Every file is a normal Excel or CSV file. Uploads show a preview first, and nothing is saved until you confirm.</p>
    <div className="import-export-cards">{cards.map(card => <article className="data-card" key={card.title}>
      <strong>{card.title}</strong><p className="settings-description">{card.text}</p>
      <div className="row-actions"><DataButtons labelled exports={card.exports} importModule={card.importModule} importLabel={card.importLabel} /></div>
    </article>)}</div>
  </section>
}
