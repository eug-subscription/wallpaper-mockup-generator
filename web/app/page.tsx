import { redirect } from "next/navigation";

// Phase 4: the app starts at New product; the library is under Library.
export default function Home() {
  redirect("/products/new");
}
