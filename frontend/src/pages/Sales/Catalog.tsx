import { useState } from "react";
import { Link } from "react-router-dom";
import { useMe } from "../../api/hooks/useAuth";
import {
  useImportProducts,
  useProducts,
  type Product,
} from "../../api/hooks/useSales";
import { DataTable, type Column } from "../../components/DataTable";
import { EmptyState } from "../../components/EmptyState";
import { Modal } from "../../components/Modal";
import { PageHeader } from "../../components/PageHeader";
import { Panel } from "../../components/Panel";
import fr from "../../i18n/fr.json";
import { formatGnf } from "./labels";
import { ProductForm } from "./ProductForm";
import { QuoteSettingsForm } from "./QuoteSettingsForm";

const labels = fr.catalog;

type Dialog =
  { kind: "product"; id?: string } | { kind: "import" } | { kind: "settings" };

const COLUMNS: Column<Product>[] = [
  {
    label: labels.name,
    render: (product) => (
      <>
        <b>{product.name}</b>
        {!product.active && <span className="mut"> ({labels.inactive})</span>}
      </>
    ),
  },
  { label: labels.unit, render: (product) => product.unit },
  {
    label: labels.price,
    numeric: true,
    render: (product) =>
      `${product.price_is_minimum ? `${labels.from} ` : ""}${formatGnf(product.unit_price_gnf)}`,
  },
];

function CsvImport() {
  const load = useImportProducts();

  return (
    <>
      <label>
        {labels.file}
        <input
          type="file"
          accept=".csv,text/csv"
          disabled={load.isPending}
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) load.mutate(file);
            event.target.value = "";
          }}
        />
      </label>
      <p className="mut">{labels.importHelp}</p>
      {load.isSuccess && (
        <p className="note">
          {load.data.imported} {labels.imported}
        </p>
      )}
      {load.isError && <p className="error">{load.error.message}</p>}
    </>
  );
}

export function Catalog() {
  const canEdit = useMe().data?.role === "owner";
  const products = useProducts();
  const [dialog, setDialog] = useState<Dialog>();
  const selectedId = dialog?.kind === "product" ? dialog.id : undefined;
  const selected = products.data?.find((product) => product.id === selectedId);
  const close = () => setDialog(undefined);

  function list() {
    if (products.isError) return <EmptyState message={labels.error} />;
    if (!products.data) return <EmptyState message={labels.loading} />;
    if (products.data.length === 0) {
      return <EmptyState message={labels.empty} />;
    }
    return (
      <DataTable
        columns={COLUMNS}
        rows={products.data}
        rowKey={(product) => product.id}
        selectedKey={selectedId}
        onSelect={
          canEdit
            ? (product) => setDialog({ kind: "product", id: product.id })
            : undefined
        }
      />
    );
  }

  return (
    <>
      <PageHeader {...labels.page}>
        <Link to="/vente">{labels.back}</Link>
      </PageHeader>
      <Panel title={labels.products}>
        <div className="row actions">
          {canEdit && (
            <>
              <button
                type="button"
                className="pri"
                onClick={() => setDialog({ kind: "product" })}
              >
                {labels.add}
              </button>
              <button
                type="button"
                onClick={() => setDialog({ kind: "import" })}
              >
                {labels.importButton}
              </button>
            </>
          )}
          <button type="button" onClick={() => setDialog({ kind: "settings" })}>
            {labels.settings}
          </button>
        </div>
        {list()}
      </Panel>
      {dialog?.kind === "product" && (
        <Modal title={selected ? labels.change : labels.add} onClose={close}>
          <ProductForm product={selected} />
        </Modal>
      )}
      {dialog?.kind === "import" && (
        <Modal title={labels.import} onClose={close}>
          <CsvImport />
        </Modal>
      )}
      {dialog?.kind === "settings" && (
        <Modal title={labels.settings} onClose={close}>
          <QuoteSettingsForm canEdit={canEdit} />
        </Modal>
      )}
    </>
  );
}
