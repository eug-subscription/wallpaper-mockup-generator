"use client";
// Edit the SKU and name (HANDOVER §7.2). They name the Drive folder, so they can change only until Save makes it.
import { Button, Description, Form, Input, Label, Modal, TextField } from "@heroui/react";
import { type FormEvent, useState } from "react";
import { rename } from "../actions";
import { useAction } from "./slot-tools";

export function RenameDialog({
  productId,
  sku: oldSku,
  name: oldName,
  onClose,
}: {
  productId: number;
  sku: string;
  name: string;
  onClose: () => void;
}) {
  const [sku, setSku] = useState(oldSku);
  const [name, setName] = useState(oldName);
  const { pending, error, run, tab } = useAction();
  const changed = sku.trim() !== oldSku || name.trim() !== oldName;
  const ready = sku.trim() !== "" && name.trim() !== "" && changed;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (ready) run(() => rename(tab, productId, sku.trim(), name.trim()), onClose);
  };
  return (
    <Modal.Backdrop isOpen onOpenChange={(open) => !open && onClose()}>
      <Modal.Container>
        <Modal.Dialog className="sm:max-w-md">
          <Modal.CloseTrigger />
          <Modal.Header>
            <Modal.Heading>Edit SKU and name</Modal.Heading>
          </Modal.Header>
          <Modal.Body>
            <Form id="rename" className="flex flex-col gap-4" onSubmit={submit}>
              <TextField variant="secondary" value={sku} onChange={setSku} isRequired maxLength={64} autoFocus>
                <Label>SKU</Label>
                <Input />
              </TextField>
              <TextField variant="secondary" value={name} onChange={setName} isRequired maxLength={300}>
                <Label>Design name</Label>
                <Input />
                <Description className="wrap-anywhere">
                  The Drive folder will be “{sku.trim() || "SKU"} – {name.trim() || "Design name"}”.
                </Description>
              </TextField>
              {error && <p className="text-sm text-danger">{error}</p>}
            </Form>
          </Modal.Body>
          <Modal.Footer>
            <Button slot="close" variant="secondary">
              Cancel
            </Button>
            <Button type="submit" form="rename" isDisabled={!ready} isPending={pending}>
              Rename
            </Button>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}
