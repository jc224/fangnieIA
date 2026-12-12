import type { FormEvent } from "react";
import { useSaveProduct, type Product } from "../../api/hooks/useSales";
import fr from "../../i18n/fr.json";

const labels = fr.catalog;

export function ProductForm({ product }: { product?: Product }) {
  const save = useSaveProduct();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const body = {
      name: String(data.get("name")),
      description: String(data.get("description")),
      unit: String(data.get("unit")),
      unit_price_gnf: Number(data.get("price")),
      price_is_minimum: data.has("minimum"),
      active: data.has("active"),
    };
    save.mutate(
      { id: product?.id, body },
      { onSuccess: () => product || form.reset() },
    );
  }

  return (
    <form onSubmit={submit}>
      <label>
        {labels.name}
        <input
          name="name"
          required
          maxLength={120}
          defaultValue={product?.name}
        />
      </label>
      <label>
        {labels.description}
        <input
          name="description"
          maxLength={500}
          defaultValue={product?.description}
        />
      </label>
      <label>
        {labels.unit}
        <input
          name="unit"
          required
          maxLength={60}
          defaultValue={product?.unit ?? labels.defaultUnit}
        />
      </label>
      <label>
        {labels.price}
        <input
          name="price"
          type="number"
          required
          min={1}
          step={1}
          defaultValue={product?.unit_price_gnf}
        />
      </label>
      <label className="row check">
        <input
          name="minimum"
          type="checkbox"
          defaultChecked={product?.price_is_minimum}
        />
        {labels.minimum}
      </label>
      <label className="row check">
        <input
          name="active"
          type="checkbox"
          defaultChecked={product?.active ?? true}
        />
        {labels.active}
      </label>
      <button type="submit" className="pri" disabled={save.isPending}>
        {product ? labels.save : labels.add}
      </button>
      {save.isSuccess && <p className="note">{labels.saved}</p>}
      {save.isError && <p className="error">{save.error.message}</p>}
    </form>
  );
}
