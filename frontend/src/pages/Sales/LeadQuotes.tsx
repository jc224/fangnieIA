import { useState, type FormEvent } from "react";
import {
  useCreateQuote,
  useProducts,
  useQuotes,
} from "../../api/hooks/useSales";
import fr from "../../i18n/fr.json";
import { formatDate, formatGnf } from "./labels";

const labels = fr.quotes;
const EMPTY_LINE = { product_id: "", quantity: 1 };

function QuoteForm({ leadId }: { leadId: string }) {
  const products = useProducts();
  const create = useCreateQuote();
  const [lines, setLines] = useState([EMPTY_LINE]);
  const available = (products.data ?? []).filter((product) => product.active);

  function change(index: number, values: Partial<typeof EMPTY_LINE>) {
    setLines(
      lines.map((line, i) => (i === index ? { ...line, ...values } : line)),
    );
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate(
      { lead_id: leadId, lines },
      { onSuccess: () => setLines([EMPTY_LINE]) },
    );
  }

  return (
    <form onSubmit={submit}>
      {lines.map((line, index) => (
        <div key={index} className="row factor">
          <select
            aria-label={labels.product}
            required
            value={line.product_id}
            onChange={(event) =>
              change(index, { product_id: event.target.value })
            }
          >
            <option value="">{labels.choose}</option>
            {available.map((product) => (
              <option key={product.id} value={product.id}>
                {product.name} · {formatGnf(product.unit_price_gnf)}
              </option>
            ))}
          </select>
          <input
            aria-label={labels.quantity}
            type="number"
            min={1}
            max={1000}
            required
            value={line.quantity}
            onChange={(event) =>
              change(index, { quantity: Number(event.target.value) })
            }
          />
        </div>
      ))}
      <div className="row">
        <button
          type="button"
          className="sm"
          onClick={() => setLines([...lines, EMPTY_LINE])}
        >
          {labels.addLine}
        </button>
        <button type="submit" className="pri sm" disabled={create.isPending}>
          {labels.generate}
        </button>
      </div>
      {create.isSuccess && <p className="note">{labels.created}</p>}
      {create.isError && <p className="error">{create.error.message}</p>}
    </form>
  );
}

export function LeadQuotes({ leadId }: { leadId: string }) {
  const quotes = useQuotes();
  const own = (quotes.data ?? []).filter((quote) => quote.lead_id === leadId);

  return (
    <>
      <h3>{labels.title}</h3>
      <ul>
        {own.map((quote) => (
          <li key={quote.id}>
            <a href={quote.pdf_url} target="_blank" rel="noreferrer">
              {quote.number}
            </a>{" "}
            · {formatGnf(quote.total_gnf)} · {labels.validUntil}{" "}
            {formatDate(quote.valid_until)} : {labels.status[quote.status]}
          </li>
        ))}
      </ul>
      <p className="mut">{labels.window}</p>
      <QuoteForm leadId={leadId} />
    </>
  );
}
