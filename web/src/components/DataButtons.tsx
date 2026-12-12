import { useRef, useState } from 'react'
import { commitImport, downloadExport, previewImport, type ExportModule, type ImportPreview } from '../api'
import { Icon, Modal } from './ui'

type ImportModule = 'products' | 'customers' | 'suppliers'

// Export (CSV / Excel) and, where the backend supports it, a checked import: preview first, then commit.
// labelled: show words on the buttons (Download Excel / Upload file) instead of bare icons.
export default function DataButtons({ exports, importModule, onImported, labelled = false, importLabel = 'Upload file' }: { exports: { module: ExportModule; label: string }[]; importModule?: ImportModule; onImported?: () => void; labelled?: boolean; importLabel?: string }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const file = useRef<HTMLInputElement>(null)

  async function run(task: () => Promise<void>) {
    setBusy(true); setError(''); setMessage('')
    try { await task() } catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong.') } finally { setBusy(false) }
  }
  const pick = (chosen: File | undefined) => { if (chosen && importModule) void run(async () => setPreview(await previewImport(importModule, chosen))) }
  const commit = () => void run(async () => {
    const result = await commitImport(preview!.id)
    setPreview(null); setMessage(`${result.counts.committed ?? 0} records imported.`); onImported?.()
  })

  return <div className="data-buttons">
    {exports.map(item => <span className="data-button-group" key={item.module}>
      <button type="button" className={labelled ? 'small-action' : 'small-action data-icon-button'} aria-label={`Export ${item.label} as CSV`} title={`Export ${item.label} as CSV`} disabled={busy} onClick={() => void run(() => downloadExport(item.module, 'csv'))}><Icon name="download" />{labelled && ' Download CSV'}</button>
      <button type="button" className={labelled ? 'small-action' : 'small-action data-icon-button'} aria-label={`Export ${item.label} as Excel`} title={`Export ${item.label} as Excel`} disabled={busy} onClick={() => void run(() => downloadExport(item.module, 'xlsx'))}><Icon name="file-spreadsheet" />{labelled && ' Download Excel'}</button>
    </span>)}
    {importModule && <><button type="button" className={labelled ? 'small-action' : 'small-action data-icon-button'} aria-label="Import CSV or Excel file" title="Import CSV or Excel file" disabled={busy} onClick={() => file.current?.click()}><Icon name="upload" />{labelled && ` ${importLabel}`}</button>
      <input ref={file} type="file" hidden accept=".csv,.xlsx,.xlsm" aria-label={`Import ${importModule} file`} onChange={e => { pick(e.target.files?.[0]); e.target.value = '' }} /></>}
    {error && <p className="error-card" role="alert">{error}</p>}
    {message && <p className="success-card" role="status">{message}</p>}
    {preview && <Modal title={`Import preview: ${preview.counts.valid} valid, ${preview.counts.invalid} invalid`} onClose={() => setPreview(null)}>
      <div className="px-5 py-4">
        {preview.status !== 'ready' && <p className="error-card">Fix the invalid rows in your file and import it again. Nothing has been saved.</p>}
        <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Row</th><th>Name</th><th>Status</th><th>Problems</th></tr></thead><tbody>
          {preview.rows.slice(0, 50).map(row => <tr key={row.row_number}><td>{row.row_number}</td><td>{String(row.data.name ?? '—')}</td><td>{row.status}</td><td>{row.errors.join('; ') || '—'}</td></tr>)}
        </tbody></table></div>
        <div className="row-actions" style={{ marginTop: 12 }}><button className="primary-action" disabled={busy || preview.status !== 'ready'} onClick={commit}>Import {preview.counts.valid} records</button><button className="refresh" onClick={() => setPreview(null)}>Cancel</button></div>
      </div>
    </Modal>}
  </div>
}