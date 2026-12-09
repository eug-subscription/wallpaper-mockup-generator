// New product (HANDOVER §7.2 screen 2): drop a design, pattern or mural, size, SKU and name.
import { NewProductForm } from "./new-product-form";

export default function NewProductPage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-6 pt-10 pb-16">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">New product</h1>
        <p className="text-sm text-muted">
          Upload a design: the app picks 10 rooms, places the design on each wall at true scale, and you review them.
        </p>
      </header>
      <NewProductForm />
    </main>
  );
}
