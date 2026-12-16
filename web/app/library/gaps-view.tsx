"use client";
// The Library's Gaps tab (HANDOVER §6.5; moved from Settings, owner, 10 Dec 2026): per folder, what a set of 10 needs
// against the approved rooms that have it, and how often the latest products got the next best room there.
import { Button, Chip, Table } from "@heroui/react";
import type { Kind } from "@/lib/display";
import type { FolderGaps, GapRow, LibraryGaps } from "@/lib/types";

const NEED_LABEL: Record<GapRow["need"], string> = {
  rooms: "Different rooms",
  wide: "Wide room",
  detail: "Detail close-up",
  person: "With a person",
  pet: "With a pet",
  candid: "Candid moment",
  themed: "Themed to the design",
  kids: "Kids’ room",
};

export const FOLDER_KIND: Record<string, Kind> = { "For murals": "murals", "For patterns": "patterns" };

export function isShort(r: GapRow): boolean {
  return r.have !== null && r.needs !== null && r.have < r.needs;
}

export function shortCount(gaps: LibraryGaps, kind: "all" | Kind): number {
  return Object.entries(gaps)
    .filter(([folder]) => kind === "all" || FOLDER_KIND[folder] === kind)
    .reduce((n, [, g]) => n + g.rows.filter(isShort).length, 0);
}

function slotsText(r: GapRow): string {
  if (r.need === "rooms") return "All";
  if (r.need === "kids") return "Kids’ designs";
  return r.slots.length > 1 ? `${r.slots[0]}–${r.slots.at(-1)}` : String(r.slots[0]);
}

export function GapsView({
  gaps,
  kind,
  show,
}: {
  gaps: LibraryGaps;
  kind: "all" | Kind;
  show: (tab: string, kind: Kind) => void;
}) {
  const folders = Object.entries(gaps).filter(([folder]) => kind === "all" || FOLDER_KIND[folder] === kind);
  return (
    <div className="flex flex-col gap-10">
      <p className="max-w-2xl text-sm text-muted">
        What each folder’s approved rooms can’t supply for a set of 10. Where no room suits a slot, the product gets the
        next best room there, marked “Next best”. Universal rooms count in both folders.
      </p>
      {folders.map(([folder, g]) => (
        <FolderTable key={folder} folder={folder} g={g} show={(tab) => show(tab, FOLDER_KIND[folder])} />
      ))}
    </div>
  );
}

function FolderTable({ folder, g, show }: { folder: string; g: FolderGaps; show: (tab: string) => void }) {
  const approved = g.rows.find((r) => r.need === "rooms")?.have ?? 0;
  const short = g.rows.some(isShort);
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="font-semibold">{folder}</h2>
          <p className="text-sm text-muted tabular-nums">
            {approved} approved · {g.to_review} to review · {g.not_prepared} not prepared
          </p>
        </div>
        <div className="flex gap-2">
          {g.to_review > 0 && (
            <Button size="sm" variant="outline" onPress={() => show("review")}>
              Review {g.to_review}
            </Button>
          )}
          {g.not_prepared > 0 && (
            <Button size="sm" variant="outline" onPress={() => show("new")}>
              Show not prepared
            </Button>
          )}
        </div>
      </div>
      <Table>
        <Table.ScrollContainer>
          <Table.Content aria-label={`What ${folder} is short of`} className="min-w-[640px]">
            <Table.Header>
              <Table.Column isRowHeader>Need</Table.Column>
              <Table.Column>Slots</Table.Column>
              <Table.Column>Approved rooms</Table.Column>
              <Table.Column>A set needs</Table.Column>
              <Table.Column>{g.products ? `Next best in the latest ${g.products} products` : "Next best"}</Table.Column>
            </Table.Header>
            <Table.Body>
              {g.rows.map((r) => (
                <Table.Row key={r.need} id={r.need}>
                  <Table.Cell className="font-medium">{NEED_LABEL[r.need]}</Table.Cell>
                  <Table.Cell className="text-muted tabular-nums">{slotsText(r)}</Table.Cell>
                  <Table.Cell className="tabular-nums">
                    {r.have === null ? (
                      <span className="text-muted">Depends on the design</span>
                    ) : (
                      <span className="inline-flex items-center gap-2">
                        {r.have}
                        {isShort(r) && (
                          <Chip size="sm" variant="soft" color="warning">
                            Short
                          </Chip>
                        )}
                      </span>
                    )}
                  </Table.Cell>
                  <Table.Cell className="text-muted tabular-nums">{r.needs ?? "–"}</Table.Cell>
                  <Table.Cell className="tabular-nums">
                    {r.products_short === null || !g.products ? (
                      <span className="text-muted">–</span>
                    ) : (
                      `${r.products_short} of ${g.products}`
                    )}
                  </Table.Cell>
                </Table.Row>
              ))}
            </Table.Body>
          </Table.Content>
        </Table.ScrollContainer>
      </Table>
      {short && (g.not_prepared > 0 || g.to_review > 0) && (
        <p className="text-sm text-muted">
          Approving the rooms to review or preparing the photos not prepared yet may fill these. Otherwise, add photos
          like these to the Drive folder.
        </p>
      )}
    </section>
  );
}
