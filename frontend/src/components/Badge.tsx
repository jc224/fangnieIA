export function Badge({ count }: { count: number }) {
  return count > 0 ? <span className="badge">{count}</span> : null;
}
