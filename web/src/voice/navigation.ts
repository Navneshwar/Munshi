// Explicit, whole-command matches keep product questions and mutations on the counter path.
const destinations = {
  Home: ['home', 'dashboard', 'டாஷ்போர்டு', 'முகப்பு'],
  Talk: ['talk', 'talk with munshi', 'munshi'],
  Stock: ['stock', 'inventory', 'items', 'ஸ்டாக்', 'இருப்பு', 'பொருட்கள்'],
  Billing: ['billing', 'bills', 'sales', 'பில்லிங்', 'பில்'],
  Customers: ['customers', 'customer', 'people', 'வாடிக்கையாளர்கள்'],
  Suppliers: ['suppliers', 'supplier', 'சப்ளையர்கள்'],
  Purchases: ['purchases', 'purchase', 'கொள்முதல்'],
  Requests: ['requests', 'follow ups', 'followups', 'waiting customers'],
  Reminders: ['reminders', 'நினைவூட்டல்கள்'],
  'Payments & credit': ['payments', 'credit', 'receivables', 'payables', 'payments and credit', 'கடன்'],
  Finance: ['finance', 'capital', 'profit and loss', 'p and l', 'நிதி'],
  Intelligence: ['business report', 'analytics', 'reports', 'intelligence'],
  Transactions: ['transactions', 'பரிவர்த்தனைகள்'],
  Catalogue: ['catalogue', 'catalog'],
  'Product information': ['product information', 'product details'],
  'Import & export': ['import and export', 'import export', 'data import'],
  'Audit logs': ['audit logs', 'audit log'],
  Settings: ['settings', 'அமைப்புகள்'],
  Help: ['help', 'உதவி'],
} as const

export type NavigationTarget = keyof typeof destinations

export function navigationTarget(text: string): NavigationTarget | null {
  const clean = text.normalize('NFKC').toLowerCase().trim()
    .replace(/[.!?,;:।]+$/u, '').replace(/[-–—]/g, ' ').replace(/\s+/g, ' ')
    .replace(/^(?:hey )?munshi[, ]+/, '').replace(/^please /, '').replace(/ please$/, '')
  const command = clean.match(/^(?:open|show|go to|switch to|take me to|navigate to) (?:the )?(.+)$/)
    ?? clean.match(/^(.+?) (?:open pannu|open pannunga|kaatu|kaattu|kattu|ku po|kku po|க்கு போ|திற|திறக்கவும்|காட்டு|காட்டவும்)$/u)
  if (!command) return null
  const name = command[1].replace(/ (?:tab|page|screen)$/, '')
  return (Object.keys(destinations) as NavigationTarget[]).find(target =>
    (destinations[target] as readonly string[]).includes(name)) ?? null
}
