import { useState, type FormEvent } from "react";
import {
  useCreateQuote,
  usePayments,
  useProducts,
  useQuotes,
  useRequestPayment,
  type Quote,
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

function QuotePayments({ quote }: { quote: Quote }) {
  const payments = usePayments();
  const request = useRequestPayment();
  const own = (payments.data ?? []).filter((one) => one.quote_id === quote.id);
  const paid = own.some((one) => one.status === "paid");
  const payable = quote.status === "sent" || quote.status === "accepted";
  const ask = (part: "deposit" | "total") =>
    request.mutate({ id: quote.id, part });

  return (
    <>
      {own.map((payment) => (
        <div key={payment.id} className="mut">
          {formatGnf(payment.amount_gnf)} :{" "}
          {labels.payment.status[payment.status]}
          {payment.status === "pending" && payment.payment_url && (
            <>
              {" · "}
              <a href={payment.payment_url} target="_blank" rel="noreferrer">
                {labels.payment.link}
              </a>
            </>
          )}
        </div>
      ))}
      {payable && (
        <div className="row">
          {!paid && quote.deposit_gnf > 0 && (
            <button
              type="button"
              className="sm"
              disabled={request.isPending}
              onClick={() => ask("deposit")}
            >
              {labels.payment.askDeposit}
            </button>
          )}
          <button
            type="button"
            className="sm"
            disabled={request.isPending}
            onClick={() => ask("total")}
          >
            {paid ? labels.payment.askBalance : labels.payment.askTotal}
          </button>
        </div>
      )}
      {request.isSuccess && <p className="note">{labels.payment.requested}</p>}
      {request.isError && <p className="error">{request.error.message}</p>}
    </>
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
            <QuotePayments quote={quote} />
          </li>
        ))}
      </ul>
      <p className="mut">{labels.window}</p>
      <QuoteForm leadId={leadId} />
    </>
  );
}
