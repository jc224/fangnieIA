import { useState } from "react";
import {
  usePayInvoice,
  useSubscription,
  type Invoice,
  type Method,
} from "../../api/hooks/useSubscription";
import { DataTable, type Column } from "../../components/DataTable";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";
import { formatGnf } from "../Sales/labels";

const labels = fr.subscription;
const METHODS = Object.keys(labels.methods) as Method[];
const TONES = { due: "gold", paid: "grn", overdue: "red" } as const;

const month = new Intl.DateTimeFormat("fr-FR", {
  month: "long",
  year: "numeric",
  timeZone: "Africa/Conakry",
});
const day = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "long",
  timeZone: "Africa/Conakry",
});

const columns: Column<Invoice>[] = [
  { label: labels.number, render: (invoice) => invoice.number },
  {
    label: labels.month,
    render: (invoice) => month.format(new Date(invoice.period_start)),
  },
  {
    label: labels.method,
    render: (invoice) =>
      invoice.method ? labels.methods[invoice.method] : "-",
  },
  {
    label: labels.state,
    render: (invoice) => (
      <Pill tone={TONES[invoice.status]}>{labels.status[invoice.status]}</Pill>
    ),
  },
  {
    label: labels.amount,
    numeric: true,
    render: (invoice) => formatGnf(invoice.amount_gnf),
  },
];

function Progress({ message }: { message: string }) {
  return (
    <div className="pstep w">
      <i />
      {message}
    </div>
  );
}

function PayInvoice({ invoice }: { invoice: Invoice }) {
  const pay = usePayInvoice();
  const [method, setMethod] = useState<Method>("orange_money");

  if (invoice.creating_link) return <Progress message={labels.creating} />;
  if (invoice.payment_url) {
    return (
      <>
        <a
          className="btn"
          href={invoice.payment_url}
          target="_blank"
          rel="noreferrer"
        >
          {labels.open}
        </a>
        <Progress message={labels.waiting} />
      </>
    );
  }
  return (
    <>
      <div className="chips" style={{ marginBottom: 12 }}>
        {METHODS.map((one) => (
          <button
            key={one}
            type="button"
            className={one === method ? "chip on" : "chip"}
            aria-pressed={one === method}
            onClick={() => setMethod(one)}
          >
            {labels.methods[one]}
          </button>
        ))}
      </div>
      <button
        type="button"
        className="pri"
        disabled={pay.isPending}
        onClick={() => pay.mutate({ id: invoice.id, method })}
      >
        {labels.pay} {formatGnf(invoice.amount_gnf)}
      </button>
      {pay.isError && <p className="error">{pay.error.message}</p>}
    </>
  );
}

export function Subscription() {
  const subscription = useSubscription();
  const data = subscription.data;
  // The oldest unpaid month first; the list starts with the latest.
  const unpaid = data?.invoices.filter((one) => one.status !== "paid").at(-1);

  return (
    <>
      <PageHeader {...fr.pages.subscription} />
      {subscription.isPending && <EmptyState message={labels.loading} />}
      {subscription.isError && (
        <EmptyState message={subscription.error.message} />
      )}
      {data && (
        <div className="grid">
          <div className="half">
            <section className="plan">
              <h2>
                {labels.offer} {labels.plans[data.plan].name}
              </h2>
              <div className="price">
                {data.price_gnf ? formatGnf(data.price_gnf) : labels.custom}
                {data.price_gnf && (
                  <span className="mut"> {labels.perMonth}</span>
                )}
              </div>
              <ul>
                {labels.plans[data.plan].features.map((feature) => (
                  <li key={feature}>{feature}</li>
                ))}
              </ul>
              {data.price_gnf && (
                <p className="mut">
                  {labels.nextInvoice}{" "}
                  {day.format(new Date(data.next_invoice_on))}
                </p>
              )}
            </section>
            <Panel
              title={
                unpaid &&
                `${labels.payMonth} ${month.format(new Date(unpaid.period_start))}`
              }
            >
              {unpaid ? (
                <PayInvoice invoice={unpaid} />
              ) : (
                <EmptyState message={labels.upToDate} />
              )}
            </Panel>
          </div>
          <Panel title={labels.invoices}>
            {data.invoices.length ? (
              <DataTable
                columns={columns}
                rows={data.invoices}
                rowKey={(invoice) => invoice.id}
              />
            ) : (
              <EmptyState message={labels.noInvoice} />
            )}
          </Panel>
        </div>
      )}
    </>
  );
}
