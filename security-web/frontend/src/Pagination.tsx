import { pageSize } from "./activity";

const maxPageIndex = Math.floor(1_000_000 / pageSize);

export function pageCount(total: number) {
  return Math.min(Math.max(1, Math.ceil(total / pageSize)), maxPageIndex + 1);
}

export function pageTokens(page: number, count: number): (number | string)[] {
  const current = page + 1;
  const start = current < 4 ? 1 : current > count - 3 ? count - 4 : current - 1;
  const end = current < 4 ? 5 : current > count - 3 ? count : current + 1;
  const pages = [1];
  for (let n = Math.max(2, start); n <= Math.min(end, count - 1); n++)
    pages.push(n);
  if (count > 1) pages.push(count);
  return pages.flatMap((n, i) => {
    const gap = n - (pages[i - 1] ?? n);
    return gap > 1 ? [`gap-${n}`, n] : [n];
  });
}

export function Pagination({
  page,
  total,
  shown,
  onPageChange,
  label = "Phân trang kết quả",
}: {
  page: number;
  total: number;
  shown?: number;
  onPageChange: (page: number) => void;
  label?: string;
}) {
  const count = pageCount(total);
  if (!total) return null;
  const first = page === 0;
  const last = page >= count - 1;
  const format = (number: number) => number.toLocaleString("vi-VN");
  const start = page * pageSize;
  return (
    <nav className="pagination" aria-label={label}>
      <span className="pagination-summary" aria-live="polite">
        {shown
          ? `${format(start + 1)}–${format(start + shown)} trên ${format(total)} bản ghi`
          : `Trang ${format(page + 1)} trên ${format(count)}`}
      </span>
      {count > 1 && (
        <div className="page-controls">
          <button
            type="button"
            disabled={first}
            onClick={() => onPageChange(0)}
          >
            « Đầu
          </button>
          <button
            type="button"
            disabled={first}
            onClick={() => onPageChange(page - 1)}
          >
            ‹ Trước
          </button>
          <div className="page-numbers">
            {pageTokens(page, count).map((token) =>
              typeof token === "number" ? (
                <button
                  type="button"
                  aria-label={`Trang ${token}`}
                  aria-current={token === page + 1 ? "page" : undefined}
                  key={token}
                  onClick={() => token !== page + 1 && onPageChange(token - 1)}
                >
                  {token}
                </button>
              ) : (
                <span key={token} aria-hidden="true">
                  …
                </span>
              ),
            )}
          </div>
          <button
            type="button"
            disabled={last}
            onClick={() => onPageChange(page + 1)}
          >
            Tiếp ›
          </button>
          <button
            type="button"
            disabled={last}
            onClick={() => onPageChange(count - 1)}
          >
            Cuối »
          </button>
        </div>
      )}
    </nav>
  );
}
