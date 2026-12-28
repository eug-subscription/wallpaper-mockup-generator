"use client";
// /admin: a card for each workspace. Its members (who may sign in), how far its setting up has got, what it spends on AI
// and may spend, its measuring-guide templates, Pause, and Open, which shows it as they see it.
import { Pencil, Plus, Xmark } from "@gravity-ui/icons";
import {
  AlertDialog,
  Button,
  Card,
  Chip,
  Description,
  Form,
  Input,
  Label,
  Modal,
  NumberField,
  TextField,
  Tooltip,
} from "@heroui/react";
import { type FormEvent, useState, useTransition } from "react";
import { money } from "@/app/costs/parts";
import { settle } from "@/lib/settle";
import { startAfresh } from "@/lib/tab";
import type { ActionResult, AdminWorkspace } from "@/lib/types";
import {
  addMember,
  createWorkspace,
  openWorkspace,
  removeMember,
  renameWorkspace,
  setCap,
  setPaused,
} from "./actions";
import { Guides } from "./guides";
import { Line } from "./line";

function useRun() {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run = (what: () => Promise<ActionResult>, then?: () => void) =>
    start(async () => {
      const r = await settle(what());
      setError(r.ok ? null : r.error);
      if (r.ok) then?.();
    });
  return { pending, error, run };
}

export function AdminView({ workspaces, open }: { workspaces: AdminWorkspace[]; open: string | null }) {
  const [creating, setCreating] = useState(false);
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Workspaces</h1>
          <p className="text-sm text-muted">Each is one shop’s own app: none can see that another exists.</p>
        </div>
        <Button onPress={() => setCreating(true)}>
          <Plus />
          New workspace
        </Button>
      </header>
      <ul className="flex flex-col gap-5">
        {workspaces.map((w) => (
          <li key={w.tag}>
            <WorkspaceCard w={w} isOpen={w.tag === open} />
          </li>
        ))}
      </ul>
      {creating && (
        <NameDialog
          title="New workspace"
          button="Create"
          initial=""
          save={createWorkspace}
          onClose={() => setCreating(false)}
        />
      )}
    </>
  );
}

const count = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

function WorkspaceCard({ w, isOpen }: { w: AdminWorkspace; isOpen: boolean }) {
  const { pending, error, run } = useRun();
  const [renaming, setRenaming] = useState(false);
  const [leaving, setLeaving] = useState<string | null>(null); // the member being taken out
  const [email, setEmail] = useState("");
  // what a new workspace sets up, in its order; Shopify is optional
  const steps = [
    { label: w.drive ? "Drive connected" : "Drive not connected", done: w.drive },
    { label: w.output ? "Output folder" : "No output folder", done: w.output },
    { label: w.library ? "Library folder" : "No library folder", done: w.library },
    ...(w.shopify ? [{ label: "Shopify connected", done: true }] : []),
  ];
  const add = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (email.trim()) run(() => addMember(w.tag, email), () => setEmail(""));
  };
  return (
    <Card>
      <Card.Header className="flex-row items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex items-center gap-1">
            <Card.Title className="truncate">{w.name}</Card.Title>
            <Tooltip delay={300}>
              <Button isIconOnly size="sm" variant="ghost" aria-label={`Rename ${w.name}`} onPress={() => setRenaming(true)}>
                <Pencil />
              </Button>
              <Tooltip.Content>Rename</Tooltip.Content>
            </Tooltip>
          </div>
          <Card.Description className="tabular-nums">
            {count(w.photos, "photo")} · {count(w.approved, "approved room")} · {count(w.products, "product")}
          </Card.Description>
        </div>
        <Button
          size="sm"
          variant={isOpen ? "secondary" : "primary"}
          isPending={pending}
          onPress={() => run(() => openWorkspace(w.tag), startAfresh)}
        >
          {isOpen ? "Open now" : "Open"}
        </Button>
      </Card.Header>
      <Card.Content className="flex flex-col gap-5">
        <div className="flex flex-wrap gap-2">
          {w.paused && (
            <Chip size="sm" variant="soft" color="danger">
              Paused
            </Chip>
          )}
          {steps.map((s) => (
            <Chip key={s.label} size="sm" variant="soft" color={s.done ? "success" : "default"}>
              {s.label}
            </Chip>
          ))}
        </div>
        <section className="flex flex-col gap-2">
          <h2 className="text-sm font-medium">Members</h2>
          {w.members.length === 0 ? (
            <p className="text-sm text-muted">None yet: only platform admins can open it.</p>
          ) : (
            <ul className="flex flex-col">
              {w.members.map((m) => (
                <li key={m} className="flex items-center justify-between gap-3">
                  <span className="min-w-0 truncate text-sm">{m}</span>
                  <Tooltip delay={300}>
                    <Button
                      isIconOnly
                      size="sm"
                      variant="ghost"
                      aria-label={`Take out ${m}`}
                      isDisabled={pending}
                      onPress={() => setLeaving(m)}
                    >
                      <Xmark />
                    </Button>
                    <Tooltip.Content>Take out</Tooltip.Content>
                  </Tooltip>
                </li>
              ))}
            </ul>
          )}
          <form onSubmit={add} className="flex gap-2 pt-1">
            <Input
              aria-label={`Add a member to ${w.name}`}
              type="email"
              variant="secondary"
              placeholder="Google account’s address"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="min-w-0 flex-1"
            />
            <Button type="submit" variant="secondary" isPending={pending} isDisabled={!email.trim()}>
              Add
            </Button>
          </form>
          {error && <p className="text-sm text-danger">{error}</p>}
        </section>
        <div className="flex flex-col divide-y divide-separator border-t border-separator">
          <Spending w={w} />
          <Guides w={w} />
          <Pausing w={w} />
        </div>
      </Card.Content>
      {renaming && (
        <NameDialog
          title="Rename workspace"
          button="Rename"
          initial={w.name}
          save={(name) => renameWorkspace(w.tag, name)}
          onClose={() => setRenaming(false)}
        />
      )}
      <AlertDialog.Backdrop isOpen={leaving !== null} onOpenChange={(o) => !o && setLeaving(null)}>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[420px]">
            <AlertDialog.Header>
              <AlertDialog.Icon status="danger" />
              <AlertDialog.Heading>Take out this member?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>
              <p>
                {leaving} can’t open {w.name} any more, from their next click. What they did stays, with their name.
              </p>
            </AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">
                Cancel
              </Button>
              <Button slot="close" variant="danger" onPress={() => leaving && run(() => removeMember(w.tag, leaving))}>
                Take out
              </Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </Card>
  );
}

// This month's AI spending against its limit. Reached, nothing new is prepared or picked until next month or a higher one.
function Spending({ w }: { w: AdminWorkspace }) {
  const [editing, setEditing] = useState(false);
  const { cap_usd: cap, spent_usd: spent } = w;
  const reached = cap !== null && spent >= cap;
  return (
    <Line
      title="AI spending this month"
      description={
        <>
          <span className="tabular-nums">
            {money(spent)}
            {cap === null ? ", with no limit" : ` of ${money(cap)}`}
          </span>
          {reached && <span className="text-danger"> · Used up: no rooms are prepared or picked. Save still works.</span>}
        </>
      }
    >
      <Button size="sm" variant="secondary" aria-label={`Monthly limit of ${w.name}`} onPress={() => setEditing(true)}>
        {cap === null ? "Set a limit" : "Change limit"}
      </Button>
      {editing && <CapDialog w={w} onClose={() => setEditing(false)} />}
    </Line>
  );
}

function CapDialog({ w, onClose }: { w: AdminWorkspace; onClose: () => void }) {
  const { pending, error, run } = useRun();
  const [usd, setUsd] = useState(w.cap_usd ?? NaN); // NaN: the field is empty
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    run(() => setCap(w.tag, Number.isNaN(usd) ? null : usd), onClose);
  };
  return (
    <Modal.Backdrop isOpen onOpenChange={(open) => !open && onClose()}>
      <Modal.Container>
        <Modal.Dialog className="sm:max-w-md">
          <Modal.CloseTrigger />
          <Modal.Header>
            <Modal.Heading>Monthly AI limit for {w.name}</Modal.Heading>
          </Modal.Header>
          <Modal.Body>
            <Form id="workspace-cap" onSubmit={submit} className="flex flex-col gap-3">
              <NumberField
                variant="secondary"
                minValue={0}
                maxValue={100000}
                value={usd}
                onChange={setUsd}
                formatOptions={{ style: "currency", currency: "USD", currencyDisplay: "narrowSymbol" }}
                autoFocus
              >
                <Label>Dollars a month</Label>
                <NumberField.Group>
                  <NumberField.Input placeholder="No limit" />
                </NumberField.Group>
                <Description>
                  Leave it empty for no limit. Once it’s used up, preparing rooms and picking them for new designs are
                  refused until the 1st. Renders and Save go on. Preparing a photo is about $0.15.
                </Description>
              </NumberField>
              {error && <p className="text-sm text-danger">{error}</p>}
            </Form>
          </Modal.Body>
          <Modal.Footer>
            <Button slot="close" variant="secondary">
              Cancel
            </Button>
            <Button type="submit" form="workspace-cap" isPending={pending}>
              Save
            </Button>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}

function Pausing({ w }: { w: AdminWorkspace }) {
  const { pending, error, run } = useRun();
  const [asking, setAsking] = useState(false);
  return (
    <Line
      title={w.paused ? "Paused" : "Pause"}
      description={
        error ? (
          <span className="text-danger">{error}</span>
        ) : w.paused ? (
          "Its members can’t sign in, and nothing is synced, prepared or saved. You can still open it."
        ) : (
          "Keeps its members out and stops its work, until you resume it."
        )
      }
    >
      {w.paused ? (
        <Button size="sm" isPending={pending} onPress={() => run(() => setPaused(w.tag, false))}>
          Resume
        </Button>
      ) : (
        <Button size="sm" variant="danger-soft" isPending={pending} onPress={() => setAsking(true)}>
          Pause
        </Button>
      )}
      <AlertDialog.Backdrop isOpen={asking} onOpenChange={setAsking}>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[420px]">
            <AlertDialog.Header>
              <AlertDialog.Icon status="warning" />
              <AlertDialog.Heading>Pause {w.name}?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>
              <p>
                Its members are signed out at their next click. Rooms waiting to be prepared go back to how they were,
                and a Save that hasn’t started doesn’t run. Nothing is deleted.
              </p>
            </AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">
                Cancel
              </Button>
              <Button slot="close" variant="danger" onPress={() => run(() => setPaused(w.tag, true))}>
                Pause
              </Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </Line>
  );
}

function NameDialog({
  title,
  button,
  initial,
  save,
  onClose,
}: {
  title: string;
  button: string;
  initial: string;
  save: (name: string) => Promise<ActionResult>;
  onClose: () => void;
}) {
  const { pending, error, run } = useRun();
  const [name, setName] = useState(initial);
  const ready = name.trim() !== "" && name.trim() !== initial;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (ready) run(() => save(name), onClose);
  };
  return (
    <Modal.Backdrop isOpen onOpenChange={(open) => !open && onClose()}>
      <Modal.Container>
        <Modal.Dialog className="sm:max-w-md">
          <Modal.CloseTrigger />
          <Modal.Header>
            <Modal.Heading>{title}</Modal.Heading>
          </Modal.Header>
          <Modal.Body>
            <Form id="workspace-name" onSubmit={submit} className="flex flex-col gap-3">
              <TextField variant="secondary" value={name} onChange={setName} isRequired maxLength={200} autoFocus>
                <Label>Name</Label>
                <Input placeholder="The business’s name" />
              </TextField>
              {error && <p className="text-sm text-danger">{error}</p>}
            </Form>
          </Modal.Body>
          <Modal.Footer>
            <Button slot="close" variant="secondary">
              Cancel
            </Button>
            <Button type="submit" form="workspace-name" isDisabled={!ready} isPending={pending}>
              {button}
            </Button>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}
