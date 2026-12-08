// Server-side: one mockup's detail, or the 404 page.
import { notFound } from "next/navigation";
import { api, ApiError } from "./api";
import type { MockupDetail } from "./types";

export async function loadMockup(id: string): Promise<MockupDetail> {
  if (!/^\d+$/.test(id)) notFound();
  try {
    return await api<MockupDetail>(`/mockups/${id}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  }
}
