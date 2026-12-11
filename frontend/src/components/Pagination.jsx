import Button from "./Button.jsx";

export default function Pagination({
  page,
  totalPages,
  total,
  itemLabel = "items",
  className = "",
  onPageChange,
}) {
  if (totalPages <= 1) {
    return null;
  }

  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4 dark:border-slate-800 ${className}`.trim()}
    >
      <p className="text-sm text-slate-600 dark:text-slate-400">
        Page {page} of {totalPages} ({total} {itemLabel})
      </p>
      <div className="flex gap-2">
        <Button
          variant="secondary"
          size="sm"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          Previous
        </Button>
        <Button
          variant="secondary"
          size="sm"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
        >
          Next
        </Button>
      </div>
    </div>
  );
}
