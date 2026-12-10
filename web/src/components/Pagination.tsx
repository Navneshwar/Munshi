type PaginationProps = {
  total: number
  page: number
  pageSize: number
  onPageChange: (page: number) => void
}

export default function Pagination({ total, page, pageSize, onPageChange }: PaginationProps) {
  const pageCount = Math.ceil(total / pageSize)
  if (pageCount < 2) return null
  const visiblePages = Array.from({ length: pageCount }, (_, index) => index + 1)
    .filter(value => value === 1 || value === pageCount || Math.abs(value - page) <= 1)

  return <nav className="pagination" aria-label="Pagination">
    <span>Showing {((page - 1) * pageSize) + 1}–{Math.min(page * pageSize, total)} of {total}</span>
    <div className="pagination-pages">
      <button aria-label="Previous page" disabled={page === 1} onClick={() => onPageChange(page - 1)}>‹</button>
      {visiblePages.map((value, index) => <span className="pagination-slot" key={value}>
        {index > 0 && value - visiblePages[index - 1] > 1 && <span aria-hidden="true">…</span>}
        <button aria-current={value === page ? 'page' : undefined} aria-label={`Page ${value}`} onClick={() => onPageChange(value)}>{value}</button>
      </span>)}
      <button aria-label="Next page" disabled={page === pageCount} onClick={() => onPageChange(page + 1)}>›</button>
    </div>
  </nav>
}
