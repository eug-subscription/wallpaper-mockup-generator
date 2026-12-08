import { redirect } from "next/navigation";

// Phase 2: the library is the app. New product, review and history arrive in Phase 4.
export default function Home() {
  redirect("/library");
}
